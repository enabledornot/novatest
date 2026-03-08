import sys
import zipfile
import re
import shutil
import os
import json

def regex_parse_title(title):
    pattern = r"^(?P<keyword>.+?)(?: Submission)?(?P<username>[a-zA-Z0-9]+)_attempt_(?P<timestamp>\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})\.txt$"
    match = re.match(pattern,title)
    if match:
        return {
            "drop_name": match.group("keyword"),
            "username": match.group("username"),
            "timestamp": match.group("timestamp")
        }
def parse_submission_contents(txt):
    in_files = False
    last_file = None
    user_files = {}
    name = ""
    date = ""
    for line in txt.split('\n'):
        if line == "":
            continue
        if line.startswith("Name: "):
            name = " ".join(line[6:].split(' ')[:-1])
        if line.startswith("Date Submitted: "):
            date = line[16:]
        if line == "Files:":
            in_files = True
        elif in_files:
            if last_file:
                user_files[last_file] = line[11:]
                last_file = None
            else:
                last_file = line[20:]
    extra_tags = {
        "student name": name,
        "submission date": date
    }
    return user_files, extra_tags
def get_main_file(file):
    last_class = None
    try:
        for line in file.read().decode('utf-8').split('\n'):
            split = line.rstrip().lstrip().split(" ")
            if len(split) > 2:
                if 'class' in split:
                    last_class = split[split.index('class')+1].replace('{','')
            if len(split) > 3:
                if split[0] == "public" and split[1] == 'static' and split[2] == 'void':
                    return last_class
    except:
        return
def get_main_file_c(file):
    last_class = None
    try:
        for line in file.read().decode('utf-8').split('\n'):
            split = line.rstrip().lstrip().split(" ")
            if len(split) >= 2:
                if split[0] == 'int' and split[1].startswith('main('):
                    return 'program'
    except:
        return
def get_main_file_python(file):
    last_class = None
    try:
        source = file.read()
        compile(source, 'program.py', "exec")
        return 'program'
    except:
        return
def find_main_files(zip_ref, student_files,extract_mode):
    if extract_mode == "java":
        for file in student_files:
            zip_path = student_files[file]
            with zip_ref.open(zip_path) as file:
                if main_file := get_main_file(file):
                    return main_file + '.java', zip_path
        return None, None
    elif extract_mode == "c":
        for file in student_files:
            zip_path = student_files[file]
            with zip_ref.open(zip_path) as file:
                if main_file := get_main_file_c(file):
                    return main_file + '.c', zip_path
        return None, None
    elif extract_mode == "python":
        for file in student_files:
            zip_path = student_files[file]
            with zip_ref.open(zip_path) as file:
                if main_file := get_main_file_python(file):
                    return main_file + '.py', zip_path
        return None, None
    else:
        print(f"invalid extract mode {extract_mode}")
def setup_directory(full_path):
    split_path = full_path.split('/')
    path = split_path[0]
    for new in split_path[1:]:
        path += '/' + new
        if not os.path.exists(path):
            os.mkdir(path)
# def setup_code_path(test_id,sub_id,extra_tags):
#     path = "code"
#     for new in [f"/{test_id}",f"/{sub_id}","/src"]:
#         path += new
#         if not os.path.exists(path):
#             os.mkdir(path)
#     full_path = f"code/{test_id}/{sub_id}"
def extract_from_zip(zip_ref,zip_path,dest):
    with zip_ref.open(zip_path) as src, open(dest,'wb') as tar:
        shutil.copyfileobj(src,tar)
def extract_program_files(zip_ref,student_files,src_folder,extract_ext,blocked_paths = []):
    for student_file in student_files:
        if student_file.endswith(extract_ext) and student_files[student_file] not in blocked_paths:
            newpath = f"{src_folder}/{student_file}"
            if not os.path.exists(newpath):
                extract_from_zip(zip_ref,student_files[student_file],newpath)
def extract_all_files(zip_ref,student_files,student_folder):
    for student_file in student_files:
        newpath = f"{student_folder}/{student_file}"
        if not os.path.exists(newpath):
            extract_from_zip(zip_ref, student_files[student_file],newpath)
def save_extra_tags(student_dir, extra_tags):
    tags_path = f"{student_dir}/tags.json"
    if os.path.exists(tags_path):
        with open(tags_path, "r") as f:
            existing_tags = json.load(f)
    else:
        existing_tags = {}
    with open(f"{student_dir}/tags.json","w") as f:
        json.dump(extra_tags | existing_tags,f,indent=4)
def extract_zip(zip_name,test_id,group_name,extract_mode,test_config):
    with zipfile.ZipFile(zip_name) as zip_ref:
        for name in zip_ref.namelist():
            if title_metadata := regex_parse_title(name):
                sub_id = title_metadata['username']
                with zip_ref.open(name) as file:
                    content = file.read().decode('utf-8')
                student_files, extra_tags = parse_submission_contents(content)
                if extract_mode != "all_files":
                    new_name, zip_path = find_main_files(zip_ref, student_files,extract_mode)
                    student_dir = f"code/{test_id}/{group_name}/{sub_id}"
                    src_folder = f"{student_dir}/src"
                    setup_directory(src_folder)
                    if 'importer_tags' in test_config:
                        for tag in test_config['importer_tags']:
                            extra_tags[tag] = test_config['importer_tags'][tag]
                    save_extra_tags(student_dir, extra_tags)
                    if new_name:
                        extract_from_zip(zip_ref,zip_path,f"{src_folder}/{new_name}")
                        extract_program_files(zip_ref,student_files,src_folder,'.'+extract_mode,blocked_paths=[zip_path])
                    else:
                        print(f"student {sub_id} no main {extract_mode} file found")
                else:
                    student_dir = f"code/{test_id}/{group_name}/{sub_id}"
                    src_folder = f"{student_dir}/src"
                    setup_directory(src_folder)
                    if 'importer_tags' in test_config:
                        for tag in test_config['importer_tags']:
                            extra_tags[tag] = test_config['importer_tags'][tag]
                    save_extra_tags(student_dir, extra_tags)
                    extract_all_files(zip_ref, student_files, student_dir)
# python importer.py import {test_id} {zip path} {java | c | python | all_files}
command = sys.argv[1]
test_id = sys.argv[2]
file = sys.argv[3]
extract_mode = sys.argv[4]
group_name = "_".join(file.split("/")[-1].split("_")[2:5])
if os.path.exists("tests/{test_id}/test_config.json"):
    with open(f"tests/{test_id}/test_config.json") as f:
        test_config = json.load(f)
else:
    test_config = {}

extract_zip(file, test_id, group_name, extract_mode, test_config)