// OWNER: salman. Delivery pipeline: runs after merge to main (SCM polling) and nightly (TimerTrigger).
// A GitHub webhook cannot reach Jenkins on a laptop -> pollSCM every 2 minutes (documented in harness/22).
// kubeconfig is a Jenkins CREDENTIAL (id: kubeconfig-test); it is never in the repository.
pipeline {
  agent any
  options { timestamps(); disableConcurrentBuilds(); skipDefaultCheckout(); timeout(time: 45, unit: 'MINUTES') }
  triggers { pollSCM('H/2 * * * *'); cron('H 2 * * *') }
  environment {
    REGISTRY = "${env.REGISTRY ?: 'localhost:5000'}"
    NS       = 'idea-validator'
    PYTHON   = 'python3'
  }
  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script { env.TAG = sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim() }
      }
    }
    stage('Build') {
      steps {
        sh 'set -eu; for d in services/*/ jobs/ingestion/ jobs/evaluation/; do s=$(basename "$d"); [ -f "$d/Dockerfile" ] || continue; docker build -f "$d/Dockerfile" -t "$s:$TAG" .; done'
      }
    }
    stage('Push') { steps { sh 'bash scripts/push_images.sh "$TAG"' } }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
          script { env.DEPLOY_STARTED = 'true' }
          sh '''#!/usr/bin/env bash
            set -euo pipefail
            kubectl apply -f k8s/namespace.yaml
            kubectl -n "$NS" get deployments -o json | python3 -c 'import json,sys; rows=json.load(sys.stdin)["items"]; [print(item["metadata"]["name"], item["metadata"].get("annotations", {}).get("deployment.kubernetes.io/revision", "")) for item in rows]' > previous-deployments.txt
            kubectl apply -f k8s/_shared/
            for f in k8s/*.yaml; do case "$f" in k8s/namespace.yaml|k8s/job-*) continue;; esac; sed "s#image: \\([a-z0-9-]*\\):IMAGE_TAG#image: $REGISTRY/\\1:$TAG#" "$f" | kubectl apply -f -; done
            for d in $(kubectl -n $NS get deploy -o name); do kubectl -n $NS rollout status $d --timeout=180s; done
          '''
        }
      }
    }
    stage('Smoke') {
      steps { withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) { sh 'bash scripts/smoke_test.sh' } }
    }
    stage('Eval') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
          sh 'kubectl -n "$NS" delete job evaluation --ignore-not-found && sed "s#evaluation:IMAGE_TAG#$REGISTRY/evaluation:$TAG#g" k8s/job-eval.yaml | kubectl apply -f - && bash scripts/check_eval.sh'
        }
      }
    }
  }
  post {
    failure {
      echo 'Pipeline failed, nothing promoted'
      script {
        if (env.DEPLOY_STARTED == 'true' && fileExists('previous-deployments.txt')) {
          withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
            sh 'while read -r service revision; do [ -n "$revision" ] || continue; kubectl -n "$NS" rollout undo "deploy/$service" --to-revision="$revision" || true; done < previous-deployments.txt'
          }
        }
      }
    }
  }
}
