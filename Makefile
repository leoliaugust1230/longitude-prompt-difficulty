IMAGE ?= pdc
comma := ,
# Optional: make build PIP_CERT=/path/to/ca.crt  (behind a TLS-intercepting proxy)
SECRET := $(if $(PIP_CERT),--secret id=pipcert$(comma)src=$(PIP_CERT))
RUN = docker run --rm -e LONGITUDE_API_KEY -e ANTHROPIC_API_KEY -v $(PWD)/outputs:/app/outputs -v $(PWD)/llm_logs:/app/llm_logs -v $(PWD)/data:/app/data -v $(PWD)/docs:/app/docs $(IMAGE)
N_SAMPLES ?= 1

.PHONY: build test features sample classify classify-offline calibrate evaluate pilot prompts augment all

build:            ## Build the Docker image
	docker build $(SECRET) -t $(IMAGE) .

test:             ## Run unit tests in the container
	docker run --rm --entrypoint python $(IMAGE) -m pytest -q

features:         ## LLM-free features + heuristic baseline
	$(RUN) features

sample:           ## Stratified 50-prompt annotation sheet
	$(RUN) sample --n 50

classify:         ## All prompts: rule bucket (baseline) + Claude's bucket per prompt (needs LONGITUDE_API_KEY or ANTHROPIC_API_KEY)
	$(RUN) classify --n-samples $(N_SAMPLES)

classify-offline: ## Heuristic-only classification, no API calls
	$(RUN) classify --offline

calibrate:        ## Fit axis cut-offs on data/labels/calibration_labels.(csv|xlsx) only, then freeze
	$(RUN) calibrate

evaluate:         ## Gold (data/labels/manual_labels.(csv|xlsx)): rule baseline vs Claude, frozen cut-offs
	$(RUN) evaluate

pilot: calibrate evaluate  ## Calibrate on the calibration set, freeze, then evaluate blind on gold

prompts:          ## Write the exact classification prompts and commands to docs/classification_prompts.md
	$(RUN) prompts

augment:          ## Part 5: harder rewrites + efficacy measurement
	$(RUN) augment --n 100

all: build test features calibrate evaluate classify
