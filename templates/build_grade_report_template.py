# One-off generator for templates/grade_report.docx.
# Only needed to (re)build the template asset; not required by template.py at grading time.
# Requires python-docx: pip install python-docx
from docx import Document

doc = Document()
doc.add_heading("Sum of Lines - Grade Report", level=1)
doc.add_paragraph("Student: {{ student_name }} ({{ sub_id }})")
doc.add_paragraph("Test: {{ test_id }} / Group: {{ group_id }}")

doc.add_heading("Smoke Test", level=2)
doc.add_paragraph("Compiles and runs: {{ smoke }}")

doc.add_heading("Correctness", level=2)
doc.add_paragraph("Multiple lines: {{ basic }}")
doc.add_paragraph("Negative numbers: {{ negative }}")
doc.add_paragraph("Extra whitespace: {{ whitespace }}")
doc.add_paragraph("Blank line handling: {{ empty_line }}")

doc.add_heading("Performance", level=2)
doc.add_paragraph("Run 1: {{ perf_0 }}s")
doc.add_paragraph("Run 2: {{ perf_1 }}s")
doc.add_paragraph("Run 3: {{ perf_2 }}s")
doc.add_paragraph("Average: {{ perf_mean }}s")

doc.add_heading("Edge Case Review", level=2)
doc.add_paragraph("Empty stdin output: {{ blank_input }}")

doc.save("templates/grade_report.docx")
print("wrote templates/grade_report.docx")
