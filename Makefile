IMAGE ?= pdc
comma := ,
# Optional: make build PIP_CERT=/path/to/ca.crt  (behind a TLS-intercepting proxy)
SECRET := $(if $(PIP_CERT),--secret id=pipcert$(comma)src=$(PIP_CERT))
RUN = docker run --rm -e LONGITUDE_API_KEY -e ANTHROPIC_API_KEY -v $(PWD)/outputs:/app/outputs -v $(PWD)/llm_logs:/app/llm_logs -v $(PWD)/data:/app/data $(IMAGE)

.PHONY: build test features sample classify classify-offline calibrate evaluate pilot augment all

build:            ## Build the Docker image
	docker build $(SECRET) -t $(IMAGE) .

test:             ## Run unit tests in the container
	docker run --rm --entrypoint python $(IMAGE) -m pytest -q

features:         ## LLM-free features + heuristic baseline
	$(RUN) features

sample:           ## Stratified 50-prompt annotation sheet
	$(RUN) sample --n 50

classify:         ## LLM classification of all prompts (needs LONGITUDE_API_KEY or ANTHROPIC_API_KEY)
	$(RUN) classify --n-samples 3

classify-offline: ## Heuristic-only classification, no API calls
	$(RUN) classify --offline

calibrate:        ## Fit axis cut-offs on data/labels/calibration_labels.csv only, then freeze
	$(RUN) calibrate

evaluate:         ## Accuracy vs data/labels/manual_labels.csv (gold), using the frozen cut-offs
	$(RUN) evaluate

pilot: calibrate evaluate  ## Calibrate on the calibration set, freeze, then evaluate blind on gold

augment:          ## Part 5: harder rewrites + efficacy measurement
	$(RUN) augment --n 100

all: build test features sample classify
