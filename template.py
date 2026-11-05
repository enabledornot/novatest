from docxtpl import DocxTemplate
import sys
import pandas as pd
import numpy as np
import os
import shutil
import statistics

def to_dct(row):
    new_data = {}
    for (key, value) in row.to_dict().items():
        if pd.notna(value):
            new_data[key] = value
    return new_data

# python template.py {CSV name} {template name (no ext)}

csv_path = sys.argv[1]
template_name = sys.argv[2]
grade_datas = pd.read_csv(csv_path)
print(grade_datas)
test_id = grade_datas['test_id'][0]
group_id = grade_datas['group_id'][0]
if not os.path.exists('generated_templates'):
    os.mkdir('generated_templates')
if not os.path.exists(f'generated_templates/{test_id}'):
    os.mkdir(f'generated_templates/{test_id}')
output_dir = f'generated_templates/{test_id}/{group_id}'
# if os.path.exists(output_dir):
#     shutil.rmtree(output_dir)
if not os.path.exists(output_dir):
    os.mkdir(output_dir)
for _, grade_data in grade_datas.iterrows():
    output_dir = f'generated_templates/{test_id}/{grade_data['group_id']}'
    if not os.path.exists(output_dir):
        os.mkdir(output_dir)
    doc = DocxTemplate(f"templates/{template_name}.docx")
    dct_data = to_dct(grade_data)
    dct_data = {k.replace('.','_'): dct_data[k] for k in dct_data}
    doc.render(dct_data| {'sum': sum, 'avg': statistics.mean})
    file_name = f"{output_dir}/{grade_data['name_id']} ({grade_data['date_str']}).docx"
    if os.path.exists(file_name):
        os.remove(file_name)
    doc.save(file_name)