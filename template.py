from docxtpl import DocxTemplate
import sys
import pandas as pd
import os
import shutil
import statistics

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
if os.path.exists(output_dir):
    shutil.rmtree(output_dir)
os.mkdir(output_dir)
for _, grade_data in grade_datas.iterrows():
    doc = DocxTemplate(f"templates/{template_name}.docx")
    doc.render(grade_data.to_dict()| {'sum': sum, 'avg': statistics.mean})
    doc.save(f"{output_dir}/{grade_data['sub_id']}.docx")