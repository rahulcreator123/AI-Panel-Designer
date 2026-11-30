from huggingface_hub import snapshot_download
from pathlib import Path
import json
import traceback

root = Path(r"D:\Panel_Designer")
target = root / "knowledge_base" / "raw_datasets"
target.mkdir(parents=True, exist_ok=True)

datasets = [
    {
        "id": "Noru1/EEReasonBench",
        "license": "Apache-2.0",
        "purpose": "Electrical engineering reasoning benchmark"
    },
    {
        "id": "Lots-of-LoRAs/task695_mmmlu_answer_generation_electrical_engineering",
        "license": "Apache-2.0",
        "purpose": "Electrical engineering knowledge evaluation"
    },
    {
        "id": "holyknight101/knowledgebase-electric_engineering_test_data",
        "license": "Apache-2.0",
        "purpose": "Electrical circuit question answering"
    },
    {
        "id": "DGRI-Lab/SIIB-Time",
        "license": "CC-BY-4.0",
        "purpose": "Power system simulation scenarios"
    }
]

manifest = []

for item in datasets:
    name = item["id"].replace("/", "__")
    destination = target / name

    print(f"\n========== {item['id']} ==========")

    try:
        path = snapshot_download(
            repo_id=item["id"],
            repo_type="dataset",
            local_dir=str(destination),
            allow_patterns=[
                "*.parquet", "*.csv", "*.json", "*.jsonl",
                "*.md", "*.txt", "*.yaml", "*.yml"
            ],
            max_workers=2
        )

        files = []
        for f in Path(path).rglob("*"):
            if f.is_file() and ".cache" not in str(f):
                files.append({
                    "file": str(f.relative_to(destination)),
                    "size_bytes": f.stat().st_size
                })

        manifest.append({
            **item,
            "status": "downloaded",
            "files": files
        })

        print("SUCCESS:", len(files), "files")

    except Exception as exc:
        manifest.append({
            **item,
            "status": "failed",
            "error": str(exc)
        })
        print("FAILED:", exc)

metadata = root / "knowledge_base" / "dataset_metadata" / "download_manifest.json"
metadata.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

print("\n========== DOWNLOAD SUMMARY ==========")
for item in manifest:
    print(item["id"], ":", item["status"])

print("\nManifest:", metadata)
