// OWNER: salman. Delivery pipeline: runs after merge to main (SCM polling) and nightly (TimerTrigger).
// A GitHub webhook cannot reach Jenkins on a laptop -> pollSCM every 2 minutes (documented in harness/22).
// kubeconfig is a Jenkins CREDENTIAL (id: kubeconfig-test); it is never in the repository.
pipeline {
  agent any
  options { timestamps(); disableConcurrentBuilds(); timeout(time: 45, unit: 'MINUTES') }
  triggers { pollSCM('H/2 * * * *'); cron('H 2 * * *') }
  environment {
    TAG      = "${env.GIT_COMMIT.take(7)}"
    REGISTRY = "${env.REGISTRY ?: 'localhost:5000'}"
    NS       = 'idea-validator'
  }
  stages {
    stage('Checkout') { steps { checkout scm; sh 'git log -1 --oneline' } }
    stage('Build') {
      steps { sh 'for d in services/*/; do s=$(basename $d); [ -f $d/Dockerfile ] && docker build -f $d/Dockerfile -t $s:$TAG . ; done' }
    }
    stage('Push') { steps { sh './scripts/push_images.sh $TAG' } }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
          sh '''
            kubectl apply -f k8s/namespace.yaml
            kubectl apply -f k8s/_shared/
            for f in k8s/*.yaml; do case "$f" in k8s/namespace.yaml|k8s/job-*|k8s/cronjob-*) continue;; esac; sed "s#image: \\([a-z0-9-]*\\):IMAGE_TAG#image: $REGISTRY/\\1:$TAG#" "$f" | kubectl apply -f -; done
            for d in $(kubectl -n $NS get deploy -o name); do kubectl -n $NS rollout status $d --timeout=180s; done
          '''
        }
      }
    }
    stage('Smoke') {
      steps { withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) { sh './scripts/smoke_test.sh' } }
    }
    stage('Eval') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
          sh 'kubectl -n $NS delete job evaluation --ignore-not-found && sed "s#IMAGE_TAG#$TAG#g" k8s/job-eval.yaml | kubectl apply -f - && ./scripts/check_eval.sh'
        }
      }
    }
  }
  post {
    failure {
      echo 'Pipeline failed, nothing promoted'
      withCredentials([file(credentialsId: 'kubeconfig-test', variable: 'KUBECONFIG')]) {
        sh 'for d in $(kubectl -n $NS get deploy -o name 2>/dev/null); do kubectl -n $NS rollout undo $d || true; done'
      }
    }
  }
}
