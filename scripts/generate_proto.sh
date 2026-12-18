set -eu
out=python/budgetgate/codecs/_proto
mkdir -p "$out"
uv run python -m grpc_tools.protoc -I proto \
  --python_out="$out" --pyi_out="$out" \
  proto/budgetgate/v1/budgetgate.proto
