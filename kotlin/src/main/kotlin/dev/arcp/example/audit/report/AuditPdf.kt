package dev.arcp.example.audit.report

import com.lowagie.text.Document
import com.lowagie.text.Element
import com.lowagie.text.Font
import com.lowagie.text.FontFactory
import com.lowagie.text.PageSize
import com.lowagie.text.Paragraph
import com.lowagie.text.pdf.PdfPCell
import com.lowagie.text.pdf.PdfPTable
import com.lowagie.text.pdf.PdfWriter
import dev.arcp.example.audit.CallGraph
import dev.arcp.example.audit.ParsedSource
import dev.arcp.example.audit.TriagedFinding
import java.io.ByteArrayOutputStream

object AuditPdf {
    fun render(triaged: List<TriagedFinding>, cg: CallGraph, src: ParsedSource): ByteArray {
        val out = ByteArrayOutputStream()
        val doc = Document(PageSize.LETTER)
        PdfWriter.getInstance(doc, out)
        doc.open()

        val title = FontFactory.getFont(FontFactory.HELVETICA_BOLD, 18f)
        val h2 = FontFactory.getFont(FontFactory.HELVETICA_BOLD, 13f)
        val mono = FontFactory.getFont(FontFactory.COURIER, 9f)

        doc.add(Paragraph("Smart Contract Audit Report", title))
        doc.add(Paragraph("AST: ${src.astId}"))
        doc.add(Paragraph("Compiler: ${src.compilerVersion}"))
        doc.add(Paragraph("Contracts: ${src.contracts.joinToString { it.name }}"))
        doc.add(Paragraph("Call-graph nodes/edges: ${cg.nodes.size}/${cg.edges.size}"))
        doc.add(Paragraph(" "))

        doc.add(Paragraph("Severity rollup", h2))
        val rollup = PdfPTable(2).apply { widthPercentage = 60f; setWidths(intArrayOf(2, 1)) }
        triaged.groupingBy { it.severity }.eachCount()
            .toSortedMap()
            .forEach { (sev, count) ->
                rollup.addCell(PdfPCell(Paragraph(sev.name)))
                rollup.addCell(PdfPCell(Paragraph(count.toString())))
            }
        if (triaged.isEmpty()) {
            rollup.addCell("No findings"); rollup.addCell("0")
        }
        doc.add(rollup)
        doc.add(Paragraph(" "))

        doc.add(Paragraph("Findings", h2))
        if (triaged.isEmpty()) {
            doc.add(Paragraph("No surviving findings after triage."))
        }
        triaged.forEach { f ->
            doc.add(Paragraph("[${f.severity}] ${f.raw.vulnerabilityClass} — ${f.raw.title}", h2))
            doc.add(Paragraph("Location: ${f.raw.location.file}:${f.raw.location.line}"))
            doc.add(Paragraph("Analyzer: ${f.raw.analyzer}"))
            doc.add(Paragraph("Description: ${f.raw.description}"))
            if (f.reasoning.isNotBlank()) doc.add(Paragraph("Triage: ${f.reasoning}"))
            if (f.mitigation.isNotBlank()) doc.add(Paragraph("Mitigation: ${f.mitigation}"))
            if (f.raw.location.snippet.isNotBlank()) {
                val snip = Paragraph(f.raw.location.snippet, mono)
                snip.alignment = Element.ALIGN_LEFT
                doc.add(snip)
            }
            doc.add(Paragraph(" "))
        }

        doc.close()
        return out.toByteArray()
    }
}
