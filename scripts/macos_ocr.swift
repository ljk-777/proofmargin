import CoreML
import Foundation
import PDFKit
import Vision

struct Line: Encodable {
    let text: String
    let confidence: Float
    let rect: [Double]
}

struct Page: Encodable {
    let number: Int
    let lines: [Line]
}

let arguments = CommandLine.arguments.dropFirst()
guard let path = arguments.first,
      let document = PDFDocument(url: URL(fileURLWithPath: path)) else {
    exit(2)
}

var results: [Page] = []
for value in arguments.dropFirst() {
    guard let number = Int(value), number >= 1,
          let page = document.page(at: number - 1) else { continue }
    let bounds = page.bounds(for: .mediaBox)
    let scale = 1700 / max(bounds.width, bounds.height)
    let size = CGSize(width: max(1, bounds.width * scale),
                      height: max(1, bounds.height * scale))
    let preview = page.thumbnail(of: size, for: .mediaBox)
    var proposed = CGRect(origin: .zero, size: size)
    guard let image = preview.cgImage(forProposedRect: &proposed, context: nil, hints: nil) else { continue }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    if #available(macOS 13.0, *) {
        request.automaticallyDetectsLanguage = true
    }
    if #available(macOS 14.0, *) {
        if let devices = try? request.supportedComputeStageDevices,
           let cpu = devices[.main]?.first(where: { device in
               if case .cpu = device { return true }
               return false
           }) {
            request.setComputeDevice(cpu, for: .main)
        }
    }
    do {
        try VNImageRequestHandler(cgImage: image).perform([request])
        let lines = (request.results ?? []).compactMap { observation -> Line? in
            guard let choice = observation.topCandidates(1).first else { return nil }
            let box = observation.boundingBox
            return Line(text: choice.string, confidence: choice.confidence,
                        rect: [box.minX, box.minY, box.maxX, box.maxY])
        }
        results.append(Page(number: number, lines: lines))
    } catch {
        results.append(Page(number: number, lines: []))
    }
}
try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(results))
