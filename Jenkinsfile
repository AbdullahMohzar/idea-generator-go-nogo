final String KUBECONFIG_CRED_ID = 'idea-validator-kubeconfig'
final String KUBECONFIG_VAR = 'KUBECONFIG'

pipeline {
  agent any

  triggers {
    pollSCM('H/2 * * * *')
    cron('0 2 * * *')
  }

  environment {
    TAG = "${env.GIT_COMMIT ? env.GIT_COMMIT.take(7) : 'local'}"
    REGISTRY = "localhost:5001"
    K8S_NAMESPACE = "idea-validator"
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
      }
    }

    stage('Build') {
      steps {
        sh 'bash ./scripts/push_images.sh --build-only "$TAG"'
      }
    }

    stage('Push') {
      steps {
        sh 'bash ./scripts/push_images.sh --push-only "$TAG"'
      }
    }

    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: KUBECONFIG_CRED_ID, variable: KUBECONFIG_VAR)]) {
          sh '''
            kubectl apply -f k8s/00-namespace.yaml
            kubectl apply -f k8s/01-configmaps.yaml
            kubectl apply -f k8s/13-storage-pvcs.yaml
            kubectl apply -f k8s/10-postgres.yaml
            kubectl apply -f k8s/11-redis.yaml
            kubectl apply -f k8s/12-qdrant.yaml
            kubectl apply -f k8s/20-core-services.yaml
            kubectl apply -f k8s/21-data-agent-services.yaml
            kubectl apply -f k8s/40-ingress.yaml
            kubectl apply -f k8s/45-hpa-gateway.yaml
            kubectl apply -f k8s/50-network-policies.yaml
            kubectl apply -f k8s/60-cronjobs.yaml
            for svc in verdict gateway ui tool-layer scouts kb analyst critic ideation scorer validators agentops orchestrator; do
              kubectl -n "${K8S_NAMESPACE}" set image "deployment/${svc}" "${svc}=${REGISTRY}/${svc}:${TAG}"
            done
          '''
        }
      }
    }

    stage('Smoke') {
      steps {
        withCredentials([file(credentialsId: KUBECONFIG_CRED_ID, variable: KUBECONFIG_VAR)]) {
          sh 'bash ./scripts/smoke_test.sh'
        }
      }
    }

    stage('Eval') {
      when {
        triggeredBy 'TimerTrigger'
      }
      steps {
        withCredentials([file(credentialsId: KUBECONFIG_CRED_ID, variable: KUBECONFIG_VAR)]) {
          sh 'bash ./scripts/check_eval.sh "$TAG"'
        }
      }
    }
  }

  post {
    failure {
      echo 'Pipeline failed, nothing promoted'
    }
  }
}
