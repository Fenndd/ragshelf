"""Synthetic, local-only T013 strategy measurement: python -m ragshelf.models.benchmark.

No library/index is opened, no cloud client is constructed, and no response text
is logged. Output and telemetry are local artifacts, never committed logs.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import time

from ragshelf.config import Settings, apply_environment
from ragshelf.embed import HarrierEmbedder
from ragshelf.llm import create_chat_client
from ragshelf.models.llama_server import LocalServer, ModelLifecycle
from ragshelf.retrieve.rerank import Qwen3Reranker, rerank
from ragshelf.retrieve.translate import translate_query


SAMPLER = r'''
param($PidFile, $OutputFile, $StopFile)
while (-not (Test-Path -LiteralPath $StopFile)) {
    try {
        $ownedIds = @(Get-Content -LiteralPath $PidFile | Where-Object { $_ -match '^\d+$' })
        $targets = [System.Collections.Generic.HashSet[int]]::new()
        foreach ($ownedId in $ownedIds) {
            $ownedId = [int]$ownedId
            [void]$targets.Add($ownedId)
            # Windows venv launchers create a child interpreter. Recursively
            # include descendants of our live worker roots, never unrelated PIDs.
            $queue = [System.Collections.Generic.Queue[int]]::new()
            $queue.Enqueue($ownedId)
            while ($queue.Count -gt 0) {
                $parentId = $queue.Dequeue()
                foreach ($child in @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $parentId")) {
                    if ($targets.Add([int]$child.ProcessId)) { $queue.Enqueue([int]$child.ProcessId) }
                }
            }
        }
        foreach ($ownedId in $targets) {
            $rows = @(Get-CimInstance -Namespace root/cimv2 -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory -Filter "Name LIKE 'pid_${ownedId}_%'" -ErrorAction Stop)
            if ($rows.Count -gt 0) {
                $dedicated = ($rows | Measure-Object -Property DedicatedUsage -Sum).Sum
                $shared = ($rows | Measure-Object -Property SharedUsage -Sum).Sum
                $local = ($rows | Measure-Object -Property LocalUsage -Sum).Sum
                $nonlocal = ($rows | Measure-Object -Property NonLocalUsage -Sum).Sum
                @{time=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();pid=$ownedId;dedicated=$dedicated;shared=$shared;local=$local;nonlocal=$nonlocal} | ConvertTo-Json -Compress | Add-Content -LiteralPath $OutputFile
            }
        }
    } catch { @{error=$_.Exception.GetType().Name} | ConvertTo-Json -Compress | Add-Content -LiteralPath $OutputFile }
    Start-Sleep -Milliseconds 500
}
'''


def run(strategy, directory):
    settings = Settings(llm={"route": "local"})
    apply_environment(settings)
    directory.mkdir(parents=True, exist_ok=True)
    pid_file, stop_file = directory / 'pids.txt', directory / 'stop'
    # Each run gets a new directory; do not overwrite somebody else's run.
    if pid_file.exists():
        raise ValueError('Benchmark directory already contains a run')
    pid_file.write_text('')
    sampler_path = directory / 'sample.ps1'
    sampler_path.write_text(SAMPLER)
    sampler = thread = None
    stop = Event()
    gpu_samples = []
    processes = []
    def sample_gpu():
        while not stop.is_set():
            try:
                temporary = pid_file.with_suffix('.tmp')
                temporary.write_text('\n'.join(str(p.pid) for p in list(processes) if p.poll() is None))
                temporary.replace(pid_file)
                output = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used,memory.total',
                    '--format=csv,noheader,nounits'], text=True, timeout=5,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                used, total = map(int, output.strip().splitlines()[0].split(','))
                # WDDM can return an unsigned underflow during model swaps. Keep
                # that observation as invalid telemetry, never a physical peak.
                gpu_samples.append((time.time(), used if 0 <= used <= total else None))
            except Exception:
                gpu_samples.append((time.time(), None))
            stop.wait(.25)
    owned_pids = []
    stages = {}
    events = []
    instrument_seconds = 0.
    server, manager = LocalServer(settings), ModelLifecycle()
    client = create_chat_client(settings)
    cpu = strategy == 'cpu'
    embedder = HarrierEmbedder(device='cpu' if cpu else 'cuda')
    scorer = Qwen3Reranker(device='cpu' if cpu else 'cuda')
    def timed(name, operation):
        events.append({'name': name, 'start': time.time()})
        before = time.monotonic()
        result = operation()
        stages[name] = round(time.monotonic() - before, 3)
        events[-1]['end'] = time.time()
        return result
    def loaded(name, model):
        nonlocal instrument_seconds
        timed(name, lambda: manager.use(model))
        process = model._process if isinstance(model, LocalServer) else model._worker._process
        processes.append(process)
        owned_pids.append(process.pid)
        # Capture loaded-idle WDDM counters even for a subsecond query embedding.
        before = time.monotonic()
        events.append({'name': name + '_telemetry_idle', 'start': time.time()})
        time.sleep(2)
        events[-1]['end'] = time.time()
        instrument_seconds += time.monotonic() - before
    # Match the configured rerank depth and chunk target with public synthetic
    # facts, repeated to exactly 500 Qwen tokenizer tokens per passage.
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(settings.models.reranker_path / 'tokenizer.json'))
    facts = [
        'Photosynthesis converts sunlight into chemical energy in plants. Chlorophyll absorbs light and plants release oxygen. ',
        'Roman engineers constructed roads and aqueducts. Rome was the capital of the Roman Empire. ',
        'Bread is prepared with flour water and yeast. Dough rises through fermentation before baking. ',
    ]
    passages = [tokenizer.decode(tokenizer.encode(facts[i % 3] * 100, add_special_tokens=False).ids[:500])
                for i in range(50)]
    try:
        # Prepare fallible fixture/model specifications before acquiring live
        # telemetry resources. Protect each acquisition, including thread.start.
        sampler = subprocess.Popen(['powershell', '-NoProfile', '-File', str(sampler_path),
                                    str(pid_file), str(directory / 'windows-memory.jsonl'), str(stop_file)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        thread = Thread(target=sample_gpu, daemon=True)
        thread.start()
        started = time.monotonic()
        loaded('server_start_translation', server)
        query = timed('translate', lambda: translate_query('Как растения превращают солнечный свет в энергию?', client))
        if cpu:
            # Keep the GPU server alive; CPU stages are sequential and do not
            # acquire its GPU guard. Their workers still have explicit owners.
            manager.active = None
        loaded('embed_load', embedder)
        timed('embed_query', lambda: embedder.embed_queries([query.english]))
        timed('embed_unload', manager.close)
        loaded('reranker_load', scorer)
        ranked = timed('rerank_50', lambda: rerank(query.english, passages, scorer, top_n=8))
        timed('reranker_unload', manager.close)
        if not cpu:
            loaded('server_start_generation', server)
        context = '\n\n'.join(passages[item.index] for item in ranked)
        completion = timed('generate', lambda: client.complete([
            {'role': 'system', 'content': 'Answer in Russian from the supplied context in at most three sentences.'},
            {'role': 'user', 'content': context + '\n\nQuestion: ' + query.original},
        ], max_tokens=160, temperature=0))
        result = {'strategy': strategy, 'stages_seconds': stages,
                  'total_seconds': round(time.monotonic() - started - instrument_seconds, 3),
                  'instrument_idle_seconds_excluded': round(instrument_seconds, 3),
                  'events': events,
                  'generation_prompt_tokens': completion.usage.prompt_tokens,
                  'generation_completion_tokens': completion.usage.completion_tokens,
                  'passage_count': len(passages), 'qwen_tokens_per_passage': 500,
                  'owned_pids': owned_pids}
    finally:
        original_error = sys.exception()
        cleanup_errors = []
        def cleanup(operation):
            try:
                operation()
            except BaseException as error:
                cleanup_errors.append(error)
        # One failed cleanup must not strand the other owned resources or hide
        # the original startup/inference exception.
        for operation in (manager.close, embedder.unload, scorer.unload, server.unload, stop.set):
            cleanup(operation)
        if thread is not None and thread.ident is not None:
            cleanup(lambda: thread.join(timeout=10))
        cleanup(stop_file.touch)
        if sampler is not None:
            def stop_sampler():
                try:
                    sampler.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    sampler.terminate()
                    try:
                        sampler.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        sampler.kill()
                        sampler.wait(timeout=5)
                except BaseException:
                    sampler.terminate()
                    sampler.wait(timeout=5)
                    raise
            cleanup(stop_sampler)
        cleanup(lambda: (directory / 'nvidia-memory.json').write_text(json.dumps(gpu_samples)))
        if cleanup_errors:
            if original_error is not None:
                original_error.add_note('Benchmark cleanup also failed: ' +
                                        ', '.join(type(error).__name__ for error in cleanup_errors))
            else:
                raise cleanup_errors[0]
    result['peak_gpu_mib'] = max(value for _, value in gpu_samples if value is not None)
    result['nvidia_samples'] = len(gpu_samples)
    result['nvidia_invalid_samples'] = sum(value is None for _, value in gpu_samples)
    result['telemetry_sampler_exit'] = sampler.returncode
    (directory / 'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('strategy', choices=['restart', 'cpu'])
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    run(args.strategy, args.directory.resolve())


if __name__ == '__main__':
    main()
