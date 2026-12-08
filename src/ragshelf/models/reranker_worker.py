"""Qwen3 worker. Only bounded JSON RPC goes to stdout; inputs stay local."""

from contextlib import redirect_stdout
import json
import sys


def main():
    model = None
    protocol = sys.stdout
    for line in sys.stdin:
        try:
            request = json.loads(line)
            with redirect_stdout(sys.stderr):
                if request["operation"] == "load" and model is None:
                    import torch
                    from sentence_transformers import CrossEncoder
                    batch_size = request["batch_size"]
                    model = CrossEncoder(request["path"], device=request["device"],
                                         local_files_only=True, trust_remote_code=False,
                                         model_kwargs={"dtype": torch.bfloat16},
                                         activation_fn=torch.nn.Sigmoid())
                    result = {"dtype": str(next(model.parameters()).dtype)}
                elif request["operation"] == "score" and model is not None:
                    result = model.predict([(request["query"], text) for text in request["passages"]],
                                           batch_size=batch_size, show_progress_bar=False).tolist()
                else:
                    raise RuntimeError("Unsupported worker operation")
            response = {"result": result}
        except Exception as error:
            response = {"error": type(error).__name__}
        protocol.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
        protocol.flush()


if __name__ == "__main__":
    main()
