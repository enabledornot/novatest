import os
import shutil
import sys
import json
import subprocess
# setup everything
job_config_path = sys.argv[1]
with open(job_config_path,"r") as f:
    job_config = json.load(f)
test_config_path = job_config['test_config_path']
with open(test_config_path + '/test_config.json',"r") as f:
    test_config = json.load(f)
global_env = test_config['global_env'] | job_config['global_env']
test_output_path = job_config['test_output_path']
# if os.path.exists(test_output_path):
#     shutil.rmtree(test_output_path)
# os.mkdir(test_output_path)

def get_test_file(test_id, type):
    input_path = f"{test_config_path}/{test_id}.{type}"
    if os.path.exists(input_path):
        with open(input_path,"r") as f:
            return f.read()
    return ''
def write_to_log(logtext):
    with open(f"{test_output_path}/result.log","a") as f:
        f.write(f"{logtext}\n")
def inject_env(txt):
    while '{' in txt:
        txt = txt.format(**global_env)
    return txt
def run_test(test):
    print(f"running test {test['test_name']}")
    command = inject_env(test['command']).split(" ")
    test_input = get_test_file(test['test_id'],'input')
    result = subprocess.run(
        command,
        input=test_input,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )
    with open(f"{test_output_path}/{test['test_id']}.output","w") as f:
        f.write(result.stdout)
    test_output = get_test_file(test['test_id'],'output')
    if test_output == result.stdout:
        write_to_log(f"TEST {test['test_id'] } SUCCESS")
        print(f"TEST {test['test_id'] } SUCCESS")
        return "SUCCESS"
    else:
        write_to_log(f"TEST {test['test_id']} FAILURE")
        print(f"TEST {test['test_id']} FAILURE")
        return "FAILURE"
results = {
    "test_results": {}
}
for test in test_config['test_cases']:
    results["test_results"][test["test_id"]] = run_test(test)
with open(f"{test_output_path}/result.json","w") as f:
    json.dump(results,f,indent=4)