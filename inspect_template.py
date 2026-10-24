from docx import Document
from pathlib import Path

path = Path(__file__).parent.parent / 'Deliverable 4 STRIDE threat modeling, final traceability and design evidence.docx'
doc = Document(path)
print('TABLES', len(doc.tables))
for number, table in enumerate(doc.tables):
    print(f'\nTABLE {number}: {len(table.rows)} rows, {len(table.columns)} cols')
    for row_number, row in enumerate(table.rows):
        print(row_number, [cell.text.replace('\n', ' / ') for cell in row.cells])
