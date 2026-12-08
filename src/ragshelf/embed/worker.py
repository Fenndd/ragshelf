"""Private local worker entry point. stdout is reserved for the JSON protocol."""

from contextlib import redirect_stdout
import json
import sys


def main():
    from . import _HarrierModel
    model = None
    protocol = sys.stdout
    try:
        for line in sys.stdin:
            try:
                request = json.loads(line)
                operation = request.pop("operation")
                with redirect_stdout(sys.stderr):
                    if operation == "load":
                        from pathlib import Path
                        if model is not None:
                            raise RuntimeError("Worker is already loaded")
                        request["path"] = Path(request["path"])
                        model = _HarrierModel(**request)
                        model.load()
                        result = {"dimension": model.dimension, "max_tokens": model.max_tokens,
                                  "dtype": str(next(model._model.parameters()).dtype)}
                    elif operation in {"passages", "queries"} and model is not None:
                        encode = model.embed_queries if operation == "queries" else model.embed_passages
                        result = encode(request["texts"]).tolist()
                    else:
                        raise RuntimeError("Unsupported worker operation")
                response = {"result": result}
            except ValueError as error:
                if str(error).startswith("Input ") and "; model limit is " in str(error):
                    response = {"error": "input_budget", "message": str(error)}
                else:
                    response = {"error": "ValueError"}
            except Exception as error:
                # Error strings from libraries can contain input text or paths.
                response = {"error": type(error).__name__}
            protocol.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
            protocol.flush()
    finally:
        if model is not None:
            model.unload()


if __name__ == "__main__":
    main()
