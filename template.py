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

def collapse_repeated_lines(text, limit=10):
    # a line repeated more than `limit` times in a row becomes "LINE (x<count>)"
    lines = text.split("\n")
    result = []
    i = 0
    while i < len(lines):
        j = i
        while j < len(lines) and lines[j] == lines[i]:
            j += 1
        count = j - i
        if count > limit:
            result.append(f"LINE (x{count})")
        else:
            result.extend(lines[i:j])
        i = j
    return "\n".join(result)

def load_output_files(test_id, group_id, sub_id):
    # same location novatest.py reads from (fetch_notes); keys match the template
    # naming, e.g. "compile.output" -> "compile_output"
    output_dir = f"code/{test_id}/{group_id}/{sub_id}/output"
    outputs = {}
    if os.path.isdir(output_dir):
        for file in os.listdir(output_dir):
            if file.endswith('.output'):
                with open(f"{output_dir}/{file}", "r") as f:
                    outputs[file.replace('.', '_')] = collapse_repeated_lines(f.read())
    return outputs

def add_avg_datapoints(data):
    avg_pts = {}
    for d in data:
        dsplit = d.split("_")
        try:
            num = int(dsplit[-1])
            el = "_".join(dsplit[:-1])
        except:
            continue
        if el not in avg_pts:
            avg_pts[el] = []
        avg_pts[el].append(data[d])
    for p in avg_pts:
        try:
            data[f'{p}_avg'] = statistics.mean(avg_pts[p])
        except:
            continue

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
    dct_data = dct_data | load_output_files(grade_data['test_id'], grade_data['group_id'], grade_data['sub_id'])
    add_avg_datapoints(dct_data)
    doc.render(dct_data| {'sum': sum, 'avg': statistics.mean, 'type': type})
    file_name = f"{output_dir}/{grade_data['name_id']} ({grade_data['date_str']}).docx"
    if os.path.exists(file_name):
        os.remove(file_name)
    doc.save(file_name)