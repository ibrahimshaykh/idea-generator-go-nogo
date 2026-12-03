# FROZEN. OWNER: JOINT.  Usage: make <target>
.PHONY: up down lint type test-a test-b test-guard own cluster deploy thin-slice migrate
SHELL := bash

hooks:         ## install the local ownership and force-push guard (run this first)
	git config core.hooksPath .githooks
	chmod +x .githooks/pre-commit .githooks/pre-push .githooks/verify_hooks.sh

up:            ## whole stack via compose
	docker compose up --build -d

down:
	docker compose down -v

migrate:       ## apply BOTH alembic branches
	alembic upgrade heads

lint:
	ruff check .

type:
	mypy services schemas scripts

test-guard:
	pytest scripts/tests -q

# Stream test targets are read from each stream's own file; the workflow YAML is never edited to add tests.
test-a:
	@grep -vE '^\s*(#|$$)' eval/test_targets_stream_a.txt | xargs -r pytest -q
test-b:
	@grep -vE '^\s*(#|$$)' eval/test_targets_stream_b.txt | xargs -r pytest -q

own:           ## run the ownership guard against origin/main (set PR_AUTHOR, PR_BRANCH, PR_TITLE)
	python scripts/check_ownership.py

cluster:       ## kind-free: minikube with Calico (CNI that ENFORCES NetworkPolicy)
	minikube start -p idea-validator --cni=calico --cpus=4 --memory=5500 --driver=docker
	kubectl --context idea-validator get pods -n kube-system -l k8s-app=calico-node

deploy:        ## build stub/real images into the minikube daemon, apply manifests
	bash scripts/deploy_local.sh

thin-slice:
	bash scripts/smoke_test.sh
