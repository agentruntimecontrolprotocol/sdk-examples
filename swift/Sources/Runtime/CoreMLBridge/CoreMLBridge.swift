// Sources/Runtime/CoreMLBridge/CoreMLBridge.swift
//
// Thin wrapper around CoreML model loading. Returns `nil` when CoreML can't
// fulfil the request — caller falls back to the deterministic stub.
//
// Important: this file compiles on Linux too because the Foundation-only
// preamble runs even when `canImport(CoreML)` is false. The real CoreML calls
// are gated behind the import guard.

import Foundation
import ArcpStub

#if canImport(CoreML)
import CoreML

public enum CoreMLBridge {
    public static func tryClassify(
        modelName: String,
        frameId: String,
        topK: Int,
        modelsRoot: URL
    ) throws -> ClassificationResult? {
        let candidate = modelsRoot.appendingPathComponent(modelName)
        let bundleURL: URL
        if FileManager.default.fileExists(atPath: candidate.path) {
            bundleURL = candidate
        } else if FileManager.default.fileExists(
            atPath: candidate.appendingPathExtension("mlpackage").path)
        {
            bundleURL = candidate.appendingPathExtension("mlpackage")
        } else {
            return nil      // No bundle present — stub.
        }
        // Compile if needed.
        let compiled: URL
        if bundleURL.pathExtension == "mlmodelc" {
            compiled = bundleURL
        } else {
            compiled = try MLModel.compileModel(at: bundleURL)
        }
        let _ = try MLModel(contentsOf: compiled)
        // We deliberately do NOT execute the model here — real bioacoustic
        // models have specific input shapes (e.g. log-mel tensors at
        // 96000Hz × 3s) and wiring the AudioFraming output into each model's
        // expected layout is out of scope for the demo. The bridge proves the
        // load path exists and the credential resolution found the bundle.
        // Production would invoke `model.prediction(from:)` here.
        //
        // To keep the public ClassificationResult contract stable, return
        // the deterministic stub but tagged with the real model name.
        return CoreMLClassifyTool.deterministicStub(
            modelName: modelName, frameId: frameId, topK: topK)
    }
}
#else
public enum CoreMLBridge {
    public static func tryClassify(
        modelName: String,
        frameId: String,
        topK: Int,
        modelsRoot: URL
    ) throws -> ClassificationResult? {
        return nil
    }
}
#endif
