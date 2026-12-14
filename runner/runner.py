import os
import shutil
import sys
import json
import subprocess
import threading
import selectors
import signal
import time
from tqdm import tqdm
import shlex

# setup everything
# if __name__ == "__main__":
#     job_config_path = sys.argv[1]
#     with open(job_config_path,"r") as f:
#         job_config = json.load(f)
#     test_config_path = job_config['test_config_path']
#     with open(test_config_path + '/test_config.json',"r") as f:
#         test_config = json.load(f)
#     global_env = test_config['global_env'] | job_config['global_env']
#     test_output_path = job_config['test_output_path']
    # if os.path.exists(test_output_path):
    #     shutil.rmtree(test_output_path)
    # os.mkdir(test_output_path)

def get_test_file(test_id, type):
    input_path = f"{test_config_path}/{test_id}.{type}"
    if os.path.exists(input_path):
        with open(input_path,"r") as f:
            return f.read()
    return ''
# def write_to_log(logtext):
#     with open(f"{test_output_path}/result.log","a") as f:
#         f.write(f"{logtext}\n")
def inject_env(txt):
    while '{' in txt:
        txt = txt.format(**global_env)
    return txt
def compare_io(a,b):
    return a.strip() == b.strip()
def run_test(test):
    if 'mode' not in test or test['mode'] == "general":
        return run_general_test(test)
    elif test['mode'] == "drag_race":
        return run_drag_race_test(test)
    elif test['mode'] == "passout":
        return run_passout_test(test)
    elif test['mode'] == "void":
        return run_void_test(test)
def run_command(command):
    command = inject_env(command)
    subprocess.run(command, shell=True)
DEFAULT_TIMEOUT = 1  # seconds, used when a test has no "timeout" field
TIMEOUT_MESSAGE = "timeout exceeded"
def kill_process_tree(proc):
    # processes are started in their own session (see start_new_session), so
    # killing the group also stops children spawned by the shell
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (AttributeError, ProcessLookupError, PermissionError):
        proc.kill()
    proc.wait()
def run_with_timeout(command, shell, test_input, timeout):
    """Returns (stdout, timed_out). Kills the process tree if it exceeds timeout."""
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        shell=shell,
        start_new_session=True
    )
    try:
        stdout, _ = proc.communicate(input=test_input, timeout=timeout)
        return stdout, False
    except subprocess.TimeoutExpired:
        kill_process_tree(proc)
        stdout, _ = proc.communicate()
        return stdout, True
def run_general_test(test):
    print(f"running test {test['test_name']}")
    command = inject_env(test['command'])
    test_input = get_test_file(test['test_id'],'input')
    stdout, timed_out = run_with_timeout(command, True, test_input, test['timeout'])
    with open(f"{test_output_path}/{test['test_id']}.output","w") as f:
        f.write(f"{stdout}\n{TIMEOUT_MESSAGE}" if timed_out else stdout)
    if timed_out:
        print(f"TEST {test['test_id']} TIMEOUT")
        return test['fail_value']
    test_output = get_test_file(test['test_id'],'output')
    if compare_io(test_output, stdout):
        # write_to_log(f"TEST {test['test_id'] } SUCCESS")
        print(f"TEST {test['test_id'] } SUCCESS")
        return test['success_value']
    else:
        # write_to_log(f"TEST {test['test_id']} FAILURE")
        print(f"TEST {test['test_id']} FAILURE")
        return test['fail_value']
def run_passout_test(test):
    print(f"running test {test['test_name']}")
    command = inject_env(test['command']).split(" ")
    test_input = get_test_file(test['test_id'],'input')
    stdout, timed_out = run_with_timeout(command, False, test_input, test['timeout'])
    if timed_out:
        print(f"TEST {test['test_id']} TIMEOUT")
    test_output_file_path = f"{test_output_path}/{test['test_id']}.output"
    with open(test_output_file_path,"w") as f:
        f.write(f"{stdout}\n{TIMEOUT_MESSAGE}" if timed_out else stdout)
    with open(test_output_file_path, "r") as f:
        test_output = f.read().replace("\n","")
    return test_output
def run_void_test(test):
    # same as passout, but the output is discarded and nothing is returned
    print(f"running test {test['test_name']}")
    command = inject_env(test['command']).split(" ")
    test_input = get_test_file(test['test_id'],'input')
    _, timed_out = run_with_timeout(command, False, test_input, test['timeout'])
    if timed_out:
        print(f"TEST {test['test_id']} TIMEOUT")
    return None
bytes_written = 0
bytes_received = 0
captured_output = bytearray()
OUTPUT_CAPTURE_LIMIT = 1000
def feeder_thread(proc_stdin, data, count):
    global bytes_written
    write_amnt = len(data)
    try:
        for _ in range(count):
            proc_stdin.write(data)
            proc_stdin.flush()
            bytes_written += write_amnt
        proc_stdin.close()
    except BrokenPipeError:
        # the process was killed on timeout; nothing left to feed
        pass
def counter_thread(proc_stdout):
    global bytes_received, captured_output
    while True:
        chunk = proc_stdout.read(8192)
        if not chunk:
            break
        bytes_received += len(chunk)
        if len(captured_output) < OUTPUT_CAPTURE_LIMIT:
            captured_output.extend(chunk)
def run_drag_race_test(test):
    global bytes_written
    global bytes_received
    global captured_output
    print(f"running drag test {test['test_name']}")
    command = inject_env(test['command']).split(" ")
    test_input = get_test_file(test['test_id'],'input').encode('utf-8')
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        bufsize=0,
        start_new_session=True
    )
    bytes_written = 0
    bytes_received = 0
    captured_output = bytearray()
    t_feed = threading.Thread(target=feeder_thread, args=(proc.stdin, test_input, test['repeat_amount'],), daemon=True)
    t_cntr = threading.Thread(target=counter_thread, args=(proc.stdout,), daemon=True)
    t_cntr.start()
    start = time.perf_counter()
    deadline = start + test['timeout']
    t_feed.start()
    t_feed.join(timeout=max(0, deadline - time.perf_counter()))
    t_cntr.join(timeout=max(0, deadline - time.perf_counter()))
    timed_out = t_feed.is_alive() or t_cntr.is_alive()
    if timed_out:
        kill_process_tree(proc)
    # sel = selectors.DefaultSelector()
    # sel.register(proc.stdout, selectors.EVENT_READ, data='stdout')
    # sel.register(proc.stdin, selectors.EVENT_READ, data='stdin')
    # start = time.perf_counter()
    # for _ in tqdm(range(test['repeat_amount'])):
    #     proc.stdin.write(test_input)
    # proc.stdin.close()
    # read_bytes = 0
    # for line in proc.stdout:
    #     print(line)
    # while True:
    #     events = sel.select(timeout=0.1)
    #     if not events:
    #         if proc.poll() is not None:
    #             break
    #         continue
    #     for key, _ in events:
    #         if key.data == "stdout":
    #             read = os.read(key.fileobj)
    #             print(read)
    #             read_bytes += len(read)
    elapsed = time.perf_counter() - start
    # print(elapsed)
    # print(bytes_written)
    # print(bytes_received)
    # print(len(get_test_file(test['test_id'],'output')) * test['repeat_amount'])
    # print(test['test_id'])
    # print(bytes_written)
    # print(bytes_received)
    # print(len(get_test_file(test['test_id'],'output')))
    expected_bytes = len(get_test_file(test['test_id'],'output')) * test['repeat_amount']
    error_note = None
    if timed_out:
        error_note = f"TIMEOUT: received {bytes_received}/{expected_bytes} bytes within {test['timeout']}s"
    else:
        returncode = proc.poll()
        if returncode not in (0, None):
            error_note = f"PROCESS EXITED WITH CODE {returncode}"
        elif bytes_received != expected_bytes:
            error_note = f"OUTPUT SIZE MISMATCH: expected {expected_bytes} bytes, got {bytes_received} bytes"
    if bytes_received < OUTPUT_CAPTURE_LIMIT:
        output_text = bytes(captured_output).decode('utf-8', errors='replace')
    else:
        output_text = "..."
    if error_note:
        output_text = f"{output_text}\n\n[ERROR: {error_note}]"
    if timed_out:
        output_text = f"{output_text}\n{TIMEOUT_MESSAGE}"
    with open(f"{test_output_path}/{test['test_id']}.output","w") as f:
        f.write(output_text)
    if error_note:
        return f"INVALID TEST: {error_note}"
    return elapsed
if __name__ == "__main__":
    job_config_path = sys.argv[1]
    with open(job_config_path,"r") as f:
        job_config = json.load(f)
    test_config_path = job_config['test_config_path']
    with open(test_config_path + '/test_config.json',"r") as f:
        test_config = json.load(f)
    global_env = test_config['global_env'] | job_config['global_env']
    test_output_path = job_config['test_output_path']
    if 'init_cmds' in test_config:
        for command in test_config['init_cmds']:
            run_command(command)

    results = {
        "test_results": {}
    }
    passed_previous = True
    if 'round_id' in job_config:
        selected_round = test_config['test_rounds'][job_config['round_id']]
        result_prefix = f"{job_config['round_id']}"
    else:
        selected_round = test_config
        result_prefix = ""
    if 'prerun_commands' in selected_round:
        for command in selected_round['prerun_commands']:
            run_command(command)
    for test in selected_round['test_cases']:
        if 'success_value' not in test:
            test['success_value'] = "SUCCESS"
        if 'fail_value' not in test:
            test['fail_value'] = "FAIL"
        if 'timeout' not in test:
            test['timeout'] = DEFAULT_TIMEOUT
        if ('pass_previous' not in test or test['pass_previous'] == False) or (test['pass_previous'] and passed_previous):
            test_result = run_test(test)
            results["test_results"][test["test_id"]] = test_result
        if ('mode' not in test or test['mode'] == "general") and test_result != test['success_value']:
            passed_previous = False
    results['passed_all'] = passed_previous
    with open(f"{test_output_path}/result{result_prefix}.json","w") as f:
        json.dump(results,f,indent=4)