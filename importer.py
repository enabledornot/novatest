import sys
import zipfile
import re
import shutil
import os
import json
from datetime import datetime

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
def save_notes(student_dir, student_id):
    notes_path = f"{student_dir}/notes.txt"
    if os.path.exists(notes_path):
        return
    with open(notes_path,"w") as f:
        f.write(f"NOTES {student_id}\n")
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
def parse_bs_folder(name):
    if not isinstance(name, str):
        return None

    # Format: 37848-171398 - Joe Shmowe - Sep 21, 2026 1151 PM
    pattern = re.compile(
        r'^(?P<id1>\d+)-(?P<id2>\d+)'      # 37848-171398
        r'\s*-\s*(?P<name>.+?)'            # Joe Shmowe
        r'\s*-\s*(?P<date>\w+ \d+, \d+)'   # Sep 21, 2026
        r'\s+(?P<time>\d+ [AP]M)$'         # 1151 PM
    )

    match = pattern.match(name.strip())
    if not match:
        return None

    result = match.groupdict()

    # Parse "Sep 21, 2026 1151 PM" into a datetime.
    # %I%M reads "1151" as hour+minute with no colon; %p reads AM/PM.
    try:
        result['date_td'] = datetime.strptime(
            f"{result['date']} {result['time']}", "%b %d, %Y %I%M %p"
        )
    except ValueError:
        result['date_td'] = None
    
    result['date_str'] = result['date_td'].strftime("%Y-%m-%d %H-%M") if result['date_td'] else None
    
    parts = result['name'].split()
    if len(parts) >= 2:
        result['name_id'] = f"{parts[-1]} {' '.join(parts[:-1])}"
    else:
        result['name_id'] = result['name']  # single token, nothing to reorder
    result['name_id'] = result['name_id'].replace(' ', '_')
    result['name_id'] = f"{result['name_id']}_{result['id1']}"

    return result
def extract_zip_bs(zip_name,test_id,group_name,extract_mode,test_config):
    with zipfile.ZipFile(zip_name) as zip_ref:
        submissions = {}
        for name in zip_ref.namelist():
            folder = name.split('/')[0]
            p_folder = parse_bs_folder(folder)
            if not p_folder:
                continue
            p_folder = p_folder | {"path": name}
            name_id = p_folder['name_id']
            sub_id = p_folder['date_str']
            if name_id not in submissions:
                submissions[name_id] = {}
            if sub_id not in submissions[name_id]:
                submissions[name_id][sub_id] = []
            submissions[name_id][sub_id].append(p_folder)
            submission = dict(sorted(submissions[name_id].items()))
        for name_id in submissions:
            canadate_subs = []
            main_subs = []
            for sub_id in submissions[name_id]:
                files = submissions[name_id][sub_id]
                student_files = {f['path'].split('/')[-1]:f['path'] for f in files}
                new_name, zip_path = find_main_files(zip_ref, student_files, extract_mode)
                if new_name:
                    new_name = new_name.split('/')[-1]
                    main_subs.append((files, student_files, new_name, zip_path, sub_id))
                else:
                    canadate_subs.append((files, student_files, new_name, zip_path, sub_id))
            to_process = []
            if len(main_subs) > 0:
                to_process = [main_subs[-1]]
            else:
                print(f"{name_id} is missing a main method in all of their submissions")
                to_process = canadate_subs
            for files, student_files, new_name, zip_path, sub_id in to_process:
                student_dir = f"code/{test_id}/{group_name}/{name_id}_{sub_id}".replace(" ","")
                src_folder = f"{student_dir}/src"
                setup_directory(src_folder)
                print(student_dir)
                extra_tags = {}
                for tag in ['name','date_str','name_id']:
                    extra_tags[tag] = files[0][tag]
                if new_name:
                    extra_tags['main_program'] = ".".join(new_name.split(".")[:-1])
                else:
                    extra_tags['main_program'] = 'program'
                if 'importer_tags' in test_config:
                    for tag in test_config['importer_tags']:
                        extra_tags[tag] = test_config['importer_tags'][tag]
                save_extra_tags(student_dir, extra_tags)
                save_notes(student_dir, f"{name_id}_{sub_id}")
                if new_name:
                    extract_from_zip(zip_ref,zip_path,f"{src_folder}/{new_name}")
                    extract_program_files(zip_ref,student_files,src_folder,'.'+extract_mode,blocked_paths=[zip_path])
                    main_set = True
                    break
                else:
                    extract_program_files(zip_ref,student_files,src_folder,'',blocked_paths=[zip_path])
# python importer.py import {test_id} {zip path} {java | c | python | all_files}
# python importer.py brightspace {test_id} {group_id} {zip_path} {java | c | python | all_files}
command = sys.argv[1]
if command == "import":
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
elif command == "brightspace":
    test_id = sys.argv[2]
    group_name = sys.argv[3]
    file = sys.argv[4]
    extract_mode = sys.argv[5]
    if os.path.exists("tests/{test_id}/test_config.json"):
        with open(f"tests/{test_id}/test_config.json") as f:
            test_config = json.load(f)
    else:
        test_config = {}
    extract_zip_bs(file, test_id, group_name, extract_mode, test_config)