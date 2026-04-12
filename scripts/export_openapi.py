#!/usr/bin/env python3
"""Export OpenAPI spec to JSON/YAML files."""

import json
import yaml
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from finzup_api.main import app

output_dir = Path(__file__).parent.parent / "openapi"

def main():
    output_dir.mkdir(exist_ok=True)
    
    openapi_spec = app.openapi()
    
    with open(output_dir / "openapi.json", "w") as f:
        json.dump(openapi_spec, f, indent=2)
    
    with open(output_dir / "openapi.yaml", "w") as f:
        yaml.dump(openapi_spec, f, default_flow_style=False, sort_keys=False)
    
    print(f"OpenAPI spec exported to {output_dir}")

if __name__ == "__main__":
    main()
