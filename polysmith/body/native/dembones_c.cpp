// Polysmith: a small C interface to the Dem Bones library (EA SEED, BSD 3-Clause), so Polysmith's Python can call
// it with ctypes. Only the library's headers are used (include/DemBones), with Eigen's (MPL-2.0); its command-line
// tool, and with it the Autodesk FBX SDK, is not built.
//
// This file: GPL-3.0-or-later, part of Polysmith. Dem Bones' own notice travels in docs/licences/dem_bones__LICENSE.md.
//
// psdb_version()                            -> "polysmith-dembones 1 (Dem Bones <commit>)"
// psdb_decompose(...)                       -> 0 on success; the weights, the bones' frame-by-frame transformations
//                                              (relative to the rest pose, 4x4 row-major) and the fit's error
#include <cstdio>
#include <cstring>
#include <vector>
#include <cmath>
#include <Eigen/Dense>
#include <DemBones/DemBonesExt.h>

#ifdef _WIN32
#define PSDB_API extern "C" __declspec(dllexport)
#else
#define PSDB_API extern "C" __attribute__((visibility("default")))
#endif

#ifndef PSDB_DEMBONES_COMMIT
#define PSDB_DEMBONES_COMMIT "unknown"
#endif

static char g_err[512] = {0};

class Quiet : public Dem::DemBonesExt<double, double> {
public:
	int maxIters = 30;
	double tol = 1e-3;
	int patience = 3;
	double lastErr = -1;
	int calm = 0;
	bool cbIterEnd() override {
		double e = rmse();
		if (lastErr > 0 && (lastErr - e) < tol * lastErr) { if (++calm >= patience) return true; } else calm = 0;
		lastErr = e;
		return false;
	}
};

PSDB_API const char* psdb_version() {
	return "polysmith-dembones 2 (Dem Bones " PSDB_DEMBONES_COMMIT ")";
}

PSDB_API const char* psdb_last_error() { return g_err; }

// rest: nV*3, frames: nFrames*nV*3 (frame-major), tris: nTri*3
// wInit: nBInit*nV (dense, may be null), mInit: nFrames*nBInit*16 (row-major 4x4, may be null), lockM: nBInit (may be null)
// lockW: nV (0..1, may be null)
// out: *nBOut, wOut (nBMax*nV dense), mOut (nFrames*nBMax*16), *rmseOut
PSDB_API int psdb_decompose(int nV, int nFrames, int nTri, const double* rest, const double* frames, const int* tris,
                            int nB, int nBInit, const double* wInit, const double* mInit, const int* lockM, const double* lockW,
                            int nIters, int nInitIters, int nTransIters, int nWeightsIters, int nnz, double weightsSmooth, double weightEps,
                            int nBMax, int* nBOut, double* wOut, double* mOut, double* rmseOut) {
	try {
		Quiet d;
		d.nV = nV; d.nS = 1; d.nF = nFrames;
		d.fStart.resize(2); d.fStart << 0, nFrames;
		d.subjectID.resize(nFrames); d.subjectID.setZero();
		d.u.resize(3, nV);
		for (int i = 0; i < nV; ++i) for (int c = 0; c < 3; ++c) d.u(c, i) = rest[i * 3 + c];
		d.v.resize(3 * nFrames, nV);
		for (int k = 0; k < nFrames; ++k) for (int i = 0; i < nV; ++i) for (int c = 0; c < 3; ++c)
			d.v(3 * k + c, i) = frames[((size_t)k * nV + i) * 3 + c];
		d.fv.resize(nTri);
		for (int t = 0; t < nTri; ++t) d.fv[t] = {tris[t * 3], tris[t * 3 + 1], tris[t * 3 + 2]};
		d.nIters = nIters; d.nInitIters = nInitIters; d.nTransIters = nTransIters; d.nWeightsIters = nWeightsIters;
		d.nnz = nnz; d.weightsSmooth = weightsSmooth;
		if (weightEps > 0) d.weightEps = weightEps;
		if (wInit && mInit && nBInit > 0) {
			d.nB = nBInit;
			d.w.resize(nBInit, nV);
			std::vector<Eigen::Triplet<double>> tr;
			for (int j = 0; j < nBInit; ++j) for (int i = 0; i < nV; ++i) {
				double x = wInit[(size_t)j * nV + i];
				if (x > 0) tr.emplace_back(j, i, x);
			}
			d.w.setFromTriplets(tr.begin(), tr.end());
			d.m.resize(4 * nFrames, 4 * nBInit);
			for (int k = 0; k < nFrames; ++k) for (int j = 0; j < nBInit; ++j) for (int r = 0; r < 4; ++r) for (int c = 0; c < 4; ++c)
				d.m(4 * k + r, 4 * j + c) = mInit[(((size_t)k * nBInit + j) * 4 + r) * 4 + c];
			d.lockM.resize(nBInit);
			for (int j = 0; j < nBInit; ++j) d.lockM(j) = lockM ? lockM[j] : 0;
			if (lockW) { d.lockW.resize(nV); for (int i = 0; i < nV; ++i) d.lockW(i) = lockW[i]; }
		} else {
			d.nB = nB;
		}
		d.compute();
		if (d.nB > nBMax) { std::snprintf(g_err, sizeof g_err, "%d bones came out, room for %d", d.nB, nBMax); return 2; }
		*nBOut = d.nB;
		std::memset(wOut, 0, sizeof(double) * (size_t)nBMax * nV);
		for (int i = 0; i < d.w.outerSize(); ++i)
			for (Eigen::SparseMatrix<double>::InnerIterator it(d.w, i); it; ++it)
				wOut[(size_t)it.row() * nV + it.col()] = it.value();
		for (int k = 0; k < nFrames; ++k) for (int j = 0; j < d.nB; ++j) for (int r = 0; r < 4; ++r) for (int c = 0; c < 4; ++c)
			mOut[(((size_t)k * nBMax + j) * 4 + r) * 4 + c] = d.m(4 * k + r, 4 * j + c);
		*rmseOut = d.rmse();
		return 0;
	} catch (const std::exception& e) {
		std::snprintf(g_err, sizeof g_err, "%s", e.what());
		return 1;
	} catch (...) {
		std::snprintf(g_err, sizeof g_err, "unknown failure");
		return 1;
	}
}
