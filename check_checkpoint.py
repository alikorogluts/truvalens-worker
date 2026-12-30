"""Compare a trusted deployed checkpoint with an optional training export. No network."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path


def digest(path):
    result = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--reference", type=Path, help="Original training export")
    parser.add_argument("--real", nargs="+", type=Path, required=True)
    parser.add_argument("--fake", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    for file in [args.weights, *args.real, *args.fake]:
        if not file.is_file():
            parser.error("missing input: " + file.name)
    fingerprint = digest(args.weights)
    print("checkpoint sha256:", fingerprint)
    if args.reference:
        if fingerprint != digest(args.reference):
            parser.error("weights differ from training export; mapping not established")
        print("Byte-identical to supplied reference.")
    else:
        print("No training export supplied; identity unverified.")
    if {digest(x) for x in args.real} & {digest(x) for x in args.fake}:
        parser.error("same image supplied for both labels")

    from PIL import Image
    from src.infrastructure.analysis.model_service import ModelService
    ModelService.MODEL_PATH = str(args.weights)
    service = ModelService()
    print("Notebook: real=0, fake=1. Current worker reads index 0 as fake.")
    for label, files in (("real", args.real), ("fake", args.fake)):
        for i, path in enumerate(files, 1):
            with Image.open(path) as image:
                probs = service.predict_probabilities(image.convert("RGB"))
            print(f"{label} #{i}: p[0]={probs[0]:.6f} p[1]={probs[1]:.6f}")
    print("Diagnostic only. No class mapping or threshold has been changed.")


if __name__ == "__main__":
    main()
