#!/usr/bin/env python3
"""Local-only LBT-167 image build. Never logs in, pushes, deploys or arms a server."""
import argparse
import hashlib
import json
import pathlib
import subprocess
import tarfile
import tempfile

SOURCE = "c628031e9fb2b511f941504a29c91e1c59dbd734"
BUILDER = "golang:1.26.8-alpine@sha256:66f9a494af2b76ecb3eab75ff47166df61caec6d200c59d556b77327493d83a8"
RUNNER = "alpine:3.21@sha256:3c81aa9a3d770b316568f4499e30461a5cd3fbd7180bd89e28e34894c7845832"
IMAGE = "labbit-backend:c1-lbt167-" + SOURCE[:7]

def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path, help="existing labbit-app Git checkout")
    parser.add_argument("output", type=pathlib.Path, help="new directory outside Git")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(mode=0o700)  # Refuse to overwrite any previous artifact/evidence.
    source = args.source.resolve()
    epoch = subprocess.check_output(["git", "-C", str(source), "show", "-s", "--format=%ct", SOURCE], text=True).strip()
    with tempfile.TemporaryDirectory(prefix="lbt167-build-") as tmp:
        context = pathlib.Path(tmp)
        archive = context / "source.tar"
        with archive.open("wb") as stream:
            run(["git", "-C", str(source), "archive", SOURCE], stdout=stream)
        with tarfile.open(archive) as stream:
            stream.extractall(context, filter="data")
        archive.unlink()
        original = (context / "Dockerfile").read_text()
        expected = 'go build -ldflags="-s -w" -o /out/labbit-server'
        if original.count(expected) != 1:
            raise SystemExit("source Dockerfile changed; review build recipe")
        dockerfile = original.replace("FROM golang:alpine AS builder", "FROM " + BUILDER + " AS builder")
        dockerfile = dockerfile.replace("FROM alpine:3.21 AS runner", "FROM " + RUNNER + " AS runner")
        dockerfile = dockerfile.replace(expected, 'go build -trimpath -buildvcs=false -tags backend_router_harness -ldflags="-s -w" -o /out/labbit-server')
        dockerfile = dockerfile.replace('go build -ldflags="-s -w" -o /out/labbit-migrate', 'go build -trimpath -buildvcs=false -ldflags="-s -w" -o /out/labbit-migrate')
        dockerfile = dockerfile.replace("apk --no-cache add ca-certificates tzdata", "apk --no-cache add ca-certificates=20260909-r0 ca-certificates-bundle=20260909-r0 tzdata=2026e-r0")
        (context / "Dockerfile").write_text(dockerfile)
        (out / "Dockerfile.harness").write_text(dockerfile)
        build = ["docker", "buildx", "build", "--platform", "linux/amd64",
                 "--provenance=false", "--build-arg", "SOURCE_DATE_EPOCH=" + epoch,
                 "--label", "org.opencontainers.image.revision=" + SOURCE,
                 "--label", "org.opencontainers.image.source=https://github.com/ktcloud4-SL/labbit-app",
                 "--label", "io.labbit.test-only=backend_router_harness",
                 "--tag", IMAGE, "--load", str(context)]
        run(build)
        config = json.loads(subprocess.check_output(["docker", "image", "inspect", IMAGE], text=True))[0]
        # Extract without ever starting the Backend entrypoint.
        cid = subprocess.check_output(["docker", "create", IMAGE], text=True).strip()
        try:
            run(["docker", "cp", cid + ":/app/labbit-server", str(out / "labbit-server")])
        finally:
            run(["docker", "rm", cid], stdout=subprocess.DEVNULL)
        run(["skopeo", "copy", "docker-daemon:" + IMAGE, "oci:" + str(out / "oci") + ":c1"], stdout=subprocess.DEVNULL)
        index = json.loads((out / "oci/index.json").read_text())
        digest = index["manifests"][0]["digest"]
        manifest = json.loads((out / "oci/blobs/sha256" / digest.split(":")[1]).read_text())
        metadata = {
            "sourceSHA": SOURCE, "builder": BUILDER, "runner": RUNNER,
            "sourceDateEpoch": int(epoch), "localImage": IMAGE,
            "dockerImageID": config["Id"], "ociManifestDigest": digest,
            "ociConfigDigest": manifest["config"]["digest"],
            "binarySHA256": hashlib.sha256((out / "labbit-server").read_bytes()).hexdigest(),
            "dockerfileSHA256": hashlib.sha256(dockerfile.encode()).hexdigest(),
            "labels": config["Config"]["Labels"],
            "published": False, "backendStarted": False,
        }
        (out / "artifact.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(json.dumps(metadata, indent=2))

if __name__ == "__main__":
    main()
