import docker
import os
import sys
import shutil
import json
import pandas as pd
import random
from tqdm import tqdm

client = docker.from_env()
client.images.build(
    path=".",
    dockerfile="Dockerfile",
    tag="novatest",
    rm=True
)
try:
    container = client.containers.get('novatest_instance')
    container.stop()
    container.remove()
except:
    pass
def suffix_keys(dct, sfx):
    return {key + sfx: value for key, value in dct.items()}
def fetch_additional_tags(test_path):
    adflag_path = f"{test_path}/tags.json"
    if os.path.exists(adflag_path):
        with open(adflag_path,"r") as f:
            return {key.replace(" ", "_"): value for key, value in json.load(f).items()}
    return {}
def fetch_all_additional_tags(test_id, group_id, sub_ids):
    submission_path = f"code/{test_id}/{group_id}"
    df = pd.DataFrame()
    for sub_id in sub_ids:
        df = pd.concat([df,pd.DataFrame([{"sub_id": sub_id, **fetch_additional_tags(f"{submission_path}/{sub_id}")}])])
    return df
def run_test_container(src, test_config, test_output, job_config):
    # if os.path.exists(test_output):
    #     shutil.rmtree(test_output)
    container = client.containers.run(
        image="novatest",
        volumes={
            f"{os.path.abspath(src)}": {
                "bind": "/source",
                "mode": "rw"
            },
            f"{os.path.abspath(test_config)}": {
                "bind": "/test_config",
                "mode": "ro"
            },
            f"{os.path.abspath(test_output)}": {
                "bind": "/test_output",
                "mode": "rw"
            },
            f"{os.path.abspath(job_config)}": {
                "bind": "/job_config.json",
                "mode": "ro"
            }
        },
        network_mode="none",
        name="novatest_instance",
        detach=True
    )
    container.wait()
    print(container.logs().decode('utf-8'))
    container.remove()
def create_job_config(path,filename,test_config_path="/test_config",test_output_path="/test_output",round_id=None):
    config = {
        "global_env": {
            "sourcedir": "/source",
            "workdir": "/work",
            "filename": filename
        },
        "test_config_path": test_config_path,
        "test_output_path": test_output_path
    }
    if round_id != None:
        config['round_id'] = round_id
    with open(path,"w") as f:
        json.dump(config, f, indent=4)
def generate_reference_output(test_id):
    run_test(test_id, 'reference')
    output_path = f"code/{test_id}/reference/output"
    test_path = f"tests/{test_id}"
    for file in os.listdir(output_path):
        if file.endswith(".output"):
            source = f"{output_path}/{file}"
            dest = f"{test_path}/{file}"
            if os.path.exists(dest):
                os.remove(dest)
            shutil.copy(source,dest)
def print_results(results,tests,sub_id):
    # print(results)
    cnt_success = 0
    failed_tests = []
    drag_results = []
    for test in tests:
        result = test['test_id']
        if result not in results:
            continue
        if 'mode' not in test or test['mode'] == "general":
            if results[result] == "SUCCESS":
                cnt_success += 1
            else:
                failed_tests.append(result)
        elif test['mode'] == 'drag_race':
            drag_results.append((test['test_id'],results[result]))
    drag_results_string = ""
    if len(drag_results) > 0:
        drag_results_string = f"drag_results: {drag_results}"
    if failed_tests == []:
        print(f"{sub_id} passed {cnt_success}/{cnt_success + len(failed_tests)} tests {drag_results_string}")
    else:
        print(f"{sub_id} passed {cnt_success}/{cnt_success + len(failed_tests)} tests, failed {failed_tests} {drag_results_string}")
def run_rounds(test_id, group_id, sub_ids = None):
    test_config_path = f"tests/{test_id}"
    with open(f"{test_config_path}/test_config.json","r") as f:
        test_config = json.load(f)
    test_config['path'] = test_config_path
    if sub_ids == None:
        sub_ids = os.listdir(f"code/{test_id}/{group_id}")
    df_final = fetch_all_additional_tags(test_id,group_id, sub_ids)
    failed_previous = set()
    if 'test_cases' in test_config:
        result = run_tests(test_id, group_id, test_config, failed_previous, sub_ids)
        df_final = pd.merge(df_final, result, on='sub_id', how='outer')
    if 'test_rounds' in test_config:
        print("-----------------------------------------------------------------------------")
        for round_id in range(len(test_config['test_rounds'])):
            df = run_tests(test_id, group_id, test_config, failed_previous, sub_ids, round_id=round_id)
            print("-----------------------------------------------------------------------------")
            if not df.empty:
                df_final = pd.merge(df_final, df, on='sub_id', how='outer')
    df_final.insert(0, 'group_id', group_id)
    df_final.insert(0, 'test_id', test_id)
    return df_final
def randomize(sub_ids, current_test):
    if 'repeat_random' in current_test and current_test['repeat_random']:
        return random.sample(sub_ids, len(sub_ids))
    else:
        return sub_ids
def run_tests(test_id, group_id, test_config, failed_previous, sub_ids, round_id=None):
    if round_id != None:
        current_test = test_config['test_rounds'][round_id]
    else:
        current_test = test_config['test_cases']
    if 'enabled' in current_test and not current_test['enabled']:
        return pd.DataFrame()
    if 'repeat_count' in current_test:
        repeat = current_test['repeat_count']
        repeat_sfx = "_{}"
    else:
        repeat = 1
        repeat_sfx = ""
    df_final = pd.DataFrame()
    for i in range(repeat):
        if i > 0:
            print("-----------------------------------------------------------------------------")
        df = pd.DataFrame()
        for sub_id in randomize(sub_ids, current_test):
            if sub_id in failed_previous and 'pass_previous' in current_test and current_test['pass_previous']:
                continue
            if 'round_name' in current_test:
                print(f"running {current_test['round_name']} on {sub_id}")
            else:
                print(f"running tests on {sub_id}")
            test_path = f"code/{test_id}/{group_id}/{sub_id}"
            results = run_test(test_path,test_config,round_id=round_id)
            # perform replacement
            if 'test_cases' in current_test:
                for test_case in current_test['test_cases']:
                    if test_case['test_id'] in results['test_results']:
                        if results['test_results'][test_case['test_id']] in test_case['replace']:
                            results['test_results'][test_case['test_id']] = test_case['replace'][results['test_results'][test_case['test_id']]]
            else:
                pass
                # STUB 
                # end
            # additional_tags = fetch_additional_tags(test_path)
            df = pd.concat([df,pd.DataFrame([{"sub_id": sub_id, **suffix_keys(results['test_results'],repeat_sfx.format(i))}])])
            if not results['passed_all']:
                failed_previous.add(sub_id)
        if df_final.empty:
            df_final = df
        else:
            df_final = pd.merge(df_final, df, on='sub_id',how='outer')
    if 'mean_values' in current_test:
        for mean_column in current_test['mean_values']:
            print(df_final)
            cols = df_final.filter(regex=rf'^{mean_column}_\d+$').columns
            df_final[cols] = df_final[cols].apply(pd.to_numeric, errors='coerce')
            print(cols)
            print(df_final[cols])
            df_final[f"{mean_column}_mean"] = df_final[cols].mean(axis=1)
    return df_final

def find_program_filename(path, program_filename):
    if program_filename == "_java":
        for file in os.listdir(path):
            if file.endswith('.java'):
                return file[:-5]
    else:
        return program_filename
def run_test(test_dir,test_config,round_id=None):
    test_src = f"{test_dir}/src"
    # test_config_path = f"tests/{test_id}"
    # with open(f"{test_config_path}/test_config.json","r") as f:
    #     test_config = json.load(f)
    test_output = f"{test_dir}/output"
    job_config_path = f"{test_dir}/job_config.json"
    program_filename = find_program_filename(test_src, test_config['program_filename'])
    if program_filename:
        create_job_config(job_config_path,program_filename,round_id=round_id)
        run_test_container(test_src, test_config['path'], test_output, job_config_path)
        if round_id is not None:
            fpath = f"{test_output}/result{round_id}.json"
        else:
            fpath = f"{test_output}/result.json"
        with open(fpath,"r") as f:
            results = json.load(f)
        # print_results(results['test_results'],test_config['test_cases'],sub_id)
        return results
    else:
        print(f"failed to find java filename on {test_id}")
if len(sys.argv) < 3:
    print("python novatest.py <test_id> <test|gen_ref>")
    sys.exit()
test_id = sys.argv[1]
command = sys.argv[2]
# command: python novatest.py {test_id} gen_ref
if command == "gen_ref":
    run_rounds(test_id,'reference',['reference'])
    # generate_reference_output(test_id)
# command: python novatest.py {test_id} test {group_id}
# command: python novatest.py {test_id} test {group_id} {sub_id}
else:
    group_id = sys.argv[3]
    # Runs all tests for specified ID from code/<test_id>/
    if command == "test":
        if len(sys.argv) == 4:
            df = run_rounds(test_id,group_id)
            df.to_csv(f"test_{test_id}_{group_id}.csv", index=False)
            print(df)
        elif len(sys.argv) == 5:
            df = run_rounds(test_id, group_id, [sys.argv[4]])
            print(df.loc[0])
            df.to_csv(f"test_{test_id}_{group_id}_{sys.argv[4]}.csv")
    # Generates output files for reference implementation and copies them into the respective tests folder
    # This is useful to generate the expected output for your test cases by using the reference implementation
    else:
        print("Invalid command")
    # run_test_container("src","test_config","test_output","job_config.json")