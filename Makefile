RELEASE ?= 25.10.r1

.PHONY: test test-all docs kb eval

test:
	uv run pytest -q

test-all:
	uv run pytest -q -m "slow or network or not slow"

docs:
	uv run sros-kb fetch-docs --release $(RELEASE)

kb:
	uv run sros-kb build --release $(RELEASE)

eval:
	uv run sros-kb eval --release $(RELEASE)
