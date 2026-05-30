// swift-tools-version:5.10
import PackageDescription

// The `/* ARCP_VERSION */` marker on the dependency line is rewritten by the
// Dockerfile at build time:
//   ARCP_SDK_VERSION=latest  →  .branch("main")
//   ARCP_SDK_VERSION=1.2.3   →  .exact("1.2.3")
//
// NOTE: Today the runtime/client target compiles against a *vendored stub* of
// the SDK surface (see `Sources/ArcpStub/`) — the PROMPT uses an idiomatic
// `@ArcpAgent` / `ctx.emit(...)` shape that does not yet exist in the
// published Swift SDK. As that surface lands upstream, drop the stub target
// and re-enable the git dependency below.
let package = Package(
    name: "BioacousticExample",
    platforms: [
        .macOS(.v13)
    ],
    products: [
        .executable(name: "BioacousticRuntime", targets: ["BioacousticRuntime"]),
        .executable(name: "bioacoustic", targets: ["BioacousticClient"]),
        .library(name: "BioacousticCore", targets: ["BioacousticCore"]),
    ],
    dependencies: [
        .package(url: "https://github.com/apple/swift-argument-parser.git", from: "1.3.0"),
        .package(url: "https://github.com/apple/swift-numerics.git", from: "1.0.0"),
        // TODO: re-enable when the @ArcpAgent surface lands in the published SDK.
        // .package(
        //     url: "https://github.com/agentruntimecontrolprotocol/swift-sdk.git",
        //     /* ARCP_VERSION */ from: "1.0.0"
        // )
    ],
    targets: [
        // -------- Stub ARCP SDK surface used by the PROMPT --------
        .target(
            name: "ArcpStub",
            path: "Sources/Runtime/Stubs"
        ),

        // -------- Reusable core: tools, audio, models, fixtures --------
        .target(
            name: "BioacousticCore",
            dependencies: [
                "ArcpStub",
                .product(name: "Numerics", package: "swift-numerics"),
            ],
            path: "Sources/Runtime",
            exclude: ["Stubs"],
            sources: [
                "Tools",
                "Models",
                "CoreMLBridge",
                "Agents",
            ]
        ),

        // -------- Runtime executable --------
        .executableTarget(
            name: "BioacousticRuntime",
            dependencies: ["BioacousticCore", "ArcpStub"],
            path: "Sources/RuntimeMain"
        ),

        // -------- Client TUI executable --------
        .executableTarget(
            name: "BioacousticClient",
            dependencies: [
                "BioacousticCore",
                "ArcpStub",
                .product(name: "ArgumentParser", package: "swift-argument-parser"),
            ],
            path: "Sources/Client"
        ),

        // -------- Smoke tests (fast, no docker, no network) --------
        .testTarget(
            name: "SmokeTests",
            dependencies: ["BioacousticCore", "ArcpStub"],
            path: "Tests/SmokeTests"
        ),
    ]
)
