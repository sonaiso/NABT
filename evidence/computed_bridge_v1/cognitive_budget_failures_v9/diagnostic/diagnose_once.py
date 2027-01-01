"""One observation of the installed worker; no budget or source changes."""
from pathlib import Path
import hashlib
import json
import os
import resource
import signal
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
QUAL = HERE.parent / 'final_qualification_001'
sys.path.insert(0, str(QUAL))
import common

REPO = common.REPO
MAKE = QUAL / 'make_attempt_004'
EXPECTED_HEAD = '49574abcf05693ddffa9de627c35bb31deca77a0'
EXPECTED_TREE = '6892d702a9bce39530c6ed71d6a7b974ac401e64'
RUSAGE_FIELDS = ('ru_utime', 'ru_stime', 'ru_maxrss', 'ru_ixrss', 'ru_idrss',
                 'ru_isrss', 'ru_minflt', 'ru_majflt', 'ru_nswap', 'ru_inblock',
                 'ru_oublock', 'ru_msgsnd', 'ru_msgrcv', 'ru_nsignals',
                 'ru_nvcsw', 'ru_nivcsw')


def usage():
    row = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {name: getattr(row, name) for name in RUSAGE_FIELDS}


def raw_save(name, value):
    path = HERE / name
    with path.open('xb') as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    return {'path': name, 'bytes': len(value), 'sha256': common.sha(path)}


def main():
    common.save(HERE / 'started.json', {
        'schema': 'nabt.cognitive-lesson-budget-diagnostic.v1',
        'started_at': common.now(), 'script_sha256': common.sha(__file__),
        'qualification': False, 'worker_invocations_authorized': 1,
        'parent_make_final_sha256': common.sha(MAKE / 'final.json'),
        'scope': 'Observe the existing invoke_bounded transport. No altered limits, no admission, no retry.',
    })
    result = {'status': 'PRECONDITION_PENDING', 'qualification': False,
              'NTP_started': False, 'worker_invocations': 0}
    before_source = before_native = None
    original_popen = subprocess.Popen
    try:
        expected_environment = json.loads((MAKE / 'environment.json').read_text())
        environment = common.execution_environment()
        if common.recorded_environment(environment) != expected_environment:
            raise ValueError('Selected execution environment differs from make4')
        os.environ.clear()
        os.environ.update(environment)
        common.save(HERE / 'environment.json', {
            'selected_make_environment': common.recorded_environment(environment),
            'policy': 'common.execution_environment; invoke_bounded removes NABT_* and fixes PYTHONPATH. Other inherited values are retained but not recorded. No credentials inspected.',
            'selected_environment_matches_make4': True,
            'full_historical_environment_equality_claimed': False,
        })
        before_source = common.source_snapshot()
        common.save(HERE / 'source_before.json', before_source)
        before_native = common.native_inventory()
        common.save(HERE / 'native_before.json', before_native)
        final = json.loads((MAKE / 'final.json').read_text())
        prior_source = json.loads((MAKE / 'source_after.json').read_text())
        prior_native = json.loads((MAKE / 'native_after.json').read_text())
        if (before_source['state']['commit'] != EXPECTED_HEAD
                or before_source['state']['tree'] != EXPECTED_TREE
                or not before_source['worktree_clean']
                or before_source['identity'] != prior_source['identity']
                or before_native != prior_native or final['status'] != 'FAILED'):
            raise ValueError('Diagnostic is not bound to the unchanged failed make4 source/native identity')
        sys.path[:0] = [str(REPO / 'src'), str(REPO)]
        from tools.grammar_catalog import gateway, operation_rag
        from tools.lexical_training import teaching
        lesson_path = REPO / 'examples/cognitive_teaching/learning.json'
        lesson = json.loads(lesson_path.read_text())
        original_schema = lesson['schema']
        lesson['schema'] = teaching.SCHEMA_V4
        request = gateway.validate_request({
            'schema': gateway.REQUEST_SCHEMA, 'route': 'cognitive.lesson',
            'payload': {'lesson': lesson}})
        snapshot_before = gateway.snapshot()
        common.save(HERE / 'gateway_snapshot_before.json', snapshot_before)
        payload = {'request': request, 'snapshot_sha256': gateway.digest(snapshot_before)}
        common.save(HERE / 'worker_payload.json', payload)
        expected_argv = operation_rag.entry_command('grammar-catalog', ['gateway-worker'])
        expected_worker_env = {key: value for key, value in os.environ.items()
                               if not key.startswith('NABT_')}
        expected_worker_env['PYTHONPATH'] = os.pathsep.join((str(REPO / 'src'), str(REPO)))
        common.save(HERE / 'contract.json', {
            'lesson_path': str(lesson_path), 'lesson_sha256': common.sha(lesson_path),
            'original_schema': original_schema, 'worker_schema': teaching.SCHEMA_V4,
            'only_request_change': 'schema replaced with installed teaching.SCHEMA_V4',
            'gateway_snapshot_sha256': payload['snapshot_sha256'],
            'argv': expected_argv, 'cwd': str(REPO),
            'maximum_request': gateway.MAX_REQUEST + 1024,
            'cpu_soft_seconds': 20, 'cpu_hard_seconds': 21, 'wall_seconds': 30,
            'fsize_bytes': operation_rag.MAX_RESULT,
            'address_space_bytes': operation_rag.MAX_ADDRESS_SPACE,
            'limits_from_installed_route': list(operation_rag.gateway_worker_limits(request['route'])),
            'instrumentation': 'Popen subclass records original communicate results and reads the already-created TemporaryFiles with pread. Does not alter argv, env, limits, worker or transport classification.',
            'python_executable': sys.executable,
            'python_sha256': common.sha(sys.executable), 'python_version': sys.version,
        })
        if operation_rag.gateway_worker_limits(request['route']) != (20, 30):
            raise ValueError('Installed route budget is not the authorized 20 CPU / 30 wall budget')
        invocations = []

        class ObservedPopen(original_popen):
            def __init__(self, argv, *args, **kwargs):
                if invocations:
                    raise ValueError('Only one worker launch is authorized')
                if (argv != expected_argv or kwargs.get('cwd') != REPO
                        or kwargs.get('env') != expected_worker_env
                        or kwargs.get('stdin') != subprocess.PIPE
                        or kwargs.get('start_new_session') is not True):
                    raise ValueError('invoke_bounded worker contract changed')
                self.observed_output = kwargs['stdout']
                self.observed_errors = kwargs['stderr']
                self.observation = {'argv': argv, 'cwd': str(kwargs['cwd']),
                    'selected_environment': common.recorded_environment(kwargs['env']),
                    'all_supplied_environment_values_match_live_invoke_policy': True,
                    'started_at': common.now(), 'communicate_calls': []}
                invocations.append(self.observation)
                super().__init__(argv, *args, **kwargs)
                self.observation['pid'] = self.pid
                result['worker_invocations'] = len(invocations)

            def communicate(self, input=None, timeout=None):
                call = {'started_at': common.now(), 'timeout': timeout,
                        'stdin_bytes': len(input) if input is not None else None,
                        'stdin_sha256': hashlib.sha256(input).hexdigest() if input is not None else None,
                        'rusage_children_before': usage()}
                start = time.monotonic()
                self.observation['communicate_calls'].append(call)
                try:
                    value = super().communicate(input=input, timeout=timeout)
                    call['completed'] = True
                    return value
                except BaseException as exc:
                    call['exception_type'] = type(exc).__name__
                    raise
                finally:
                    call['elapsed_seconds'] = time.monotonic() - start
                    call['finished_at'] = common.now()
                    call['returncode'] = self.returncode
                    call['rusage_children_after'] = usage()
                    call['rusage_children_delta'] = {
                        name: call['rusage_children_after'][name] - call['rusage_children_before'][name]
                        for name in RUSAGE_FIELDS if name != 'ru_maxrss'}
                    call['maxrss_note'] = 'ru_maxrss is a historical maximum; before/after are recorded, not treated as additive worker memory.'
                    if self.returncode is not None:
                        call['termination_signal'] = (
                            {'number': -self.returncode, 'name': signal.Signals(-self.returncode).name}
                            if self.returncode < 0 else None)
                        suffix = len(self.observation['communicate_calls'])
                        for label, stream in (('stdout', self.observed_output), ('stderr', self.observed_errors)):
                            length = os.fstat(stream.fileno()).st_size
                            data = os.pread(stream.fileno(), length, 0)
                            call[label] = raw_save(f'worker_{label}_{suffix}.bin', data)
                            call[label]['fstat_length'] = length
                    common.save(HERE / ('communicate_' + str(len(self.observation['communicate_calls'])) + '.json'), call)

        subprocess.Popen = ObservedPopen
        result['status'] = 'WORKER_MEASUREMENT_STARTED'
        began = time.monotonic()
        try:
            transport_result = operation_rag.invoke_bounded(
                'gateway-worker', payload, maximum_request=gateway.MAX_REQUEST + 1024)
        finally:
            subprocess.Popen = original_popen
            result['transport_elapsed_seconds'] = time.monotonic() - began
            common.save(HERE / 'worker_observations.json', invocations)
        common.save(HERE / 'transport_result.json', transport_result)
        snapshot_after = gateway.snapshot()
        common.save(HERE / 'gateway_snapshot_after.json', snapshot_after)
        result.update(status='DIAGNOSTIC_COMPLETE',
                      transport_execution_status=transport_result.get('execution_status'),
                      transport_code=transport_result.get('code'),
                      gateway_snapshot_unchanged=snapshot_before == snapshot_after)
    except BaseException as exc:
        result.update(status='DIAGNOSTIC_ERROR', exception_type=type(exc).__name__,
                      exception_message=str(exc))
        raw_save('diagnostic_traceback.txt', traceback.format_exc().encode())
    finally:
        subprocess.Popen = original_popen
        after_source = common.source_snapshot()
        common.save(HERE / 'source_after.json', after_source)
        after_native = common.native_inventory()
        common.save(HERE / 'native_after.json', after_native)
        result.update(finished_at=common.now(),
                      source_unchanged=before_source is not None and before_source['identity'] == after_source['identity'],
                      native_unchanged=before_native is not None and before_native == after_native,
                      head=after_source['state']['commit'], tree=after_source['state']['tree'],
                      source_identity=after_source['identity'],
                      release_qualified=False,
                      conclusion_scope='One diagnostic worker run only; make4 remains FAILED. No resource policy change or NTP qualification.')
        result['files'] = {p.name: {'bytes': p.stat().st_size, 'sha256': common.sha(p)}
                           for p in sorted(HERE.iterdir()) if p.is_file() and p.name != 'final.json'}
        common.save(HERE / 'final.json', result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result['status'] == 'DIAGNOSTIC_COMPLETE' and result['source_unchanged'] and result['native_unchanged'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
