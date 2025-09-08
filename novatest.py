import docker
import os
import sys
import shutil
import json

client = docker.from_env()
client.images.build(
    path=".",
    dockerfile="Dockerfile",
    tag="novatest",
    rm=True
)

def run_test_container(src, test_config, test_output, job_config):
    if os.path.exists(test_output):
        shutil.rmtree(test_output)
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
    # print(container.logs().decode('utf-8'))
    container.remove()
def create_job_config(path,test_config_path="/test_config",test_output_path="/test_output"):
    config = {
        "global_env": {
            "sourcedir": "/source",
            "workdir": "/work"
        },
        "test_config_path": test_config_path,
        "test_output_path": test_output_path
    }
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
def run_tests(test_id):
    for sub_id in os.listdir(f"code/{test_id}"):
        if sub_id == "reference":
            continue
        run_test(test_id, sub_id)
def run_test(test_id,sub_id):
    test_dir = f"code/{test_id}/{sub_id}"
    test_src = f"{test_dir}/src"
    test_config_path = f"tests/{test_id}"
    test_output = f"{test_dir}/output"
    job_config_path = f"{test_dir}/job_config.json"
    create_job_config(job_config_path)
    run_test_container(test_src, test_config_path, test_output, job_config_path)
    with open(f"{test_output}/result.json","r") as f:
        return json.dump(f)
if len(sys.argv) != 3:
    print("python novatest.py <test|gen_ref> <test_id>")
    sys.exit()
command = sys.argv[1]
test_id = sys.argv[2]
# Runs all tests for specified ID from code/<test_id>/
if command == "test":
    run_tests(test_id)
# Generates output files for reference implementation and copies them into the respective tests folder
# This is useful to generate the expected output for your test cases by using the reference implementation
elif command == "gen_ref":
    generate_reference_output(test_id)
else:
    print("Invalid command")
# run_test_container("src","test_config","test_output","job_config.json")