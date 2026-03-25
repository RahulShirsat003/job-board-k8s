# 🚀 TalentBridge — Job Board Platform on AWS EKS

A cloud-native, microservices-based Job Board Platform deployed on **AWS EKS** using **Helm**, provisioned with **Terraform**, and automated via **GitHub Actions CI/CD**.

---

## 🏗️ Architecture

```
Internet
   │
   ▼
NGINX Ingress (Load Balancer)
   │
   ├──► /api/auth/*        → Auth Service        (Flask, Port 5001)
   ├──► /api/jobs/*        → Job Service          (Flask, Port 5002)
   ├──► /api/applications/*→ Application Service  (Flask, Port 5003)
   └──► /*                 → Frontend             (Nginx, Port 80)
```

### Microservices
| Service | Responsibility | Port |
|---|---|---|
| **Auth Service** | Register, Login, JWT token issue & verify | 5001 |
| **Job Service** | Post, list, search, manage jobs | 5002 |
| **Application Service** | Apply for jobs, track application status | 5003 |
| **Frontend** | HTML/JS UI served via Nginx | 80 |

### Infrastructure
- **AWS EKS** — Managed Kubernetes cluster (v1.29)
- **AWS ECR** — Private Docker image registry per service
- **Terraform** — IaC for VPC, subnets, EKS, ECR, IAM
- **Helm** — Kubernetes package manager for deployments
- **HPA** — Horizontal Pod Autoscaler (2–6 replicas per service)
- **GitHub Actions** — CI/CD: lint → plan → build → push → deploy

---

## 📁 Project Structure

```
job-board-k8s/
├── services/
│   ├── auth-service/         # Flask JWT auth API
│   ├── job-service/          # Flask jobs API
│   ├── application-service/  # Flask applications API
│   └── frontend/             # Nginx + HTML/JS UI
├── helm/
│   └── job-board/            # Helm chart (deployments, services, ingress, hpa)
├── terraform/
│   ├── main.tf               # VPC, subnets, ECR, S3 backend
│   ├── eks.tf                # EKS cluster, node group, IAM roles
│   └── variables.tf
├── .github/
│   └── workflows/
│       └── deploy.yml        # Full CI/CD pipeline
└── docker-compose.yml        # Local development
```

---

## 🛠️ Prerequisites

- AWS CLI configured (`aws configure`)
- Terraform >= 1.5
- kubectl
- Helm >= 3.13
- Docker
- Python 3.11+

---

## 🚦 Getting Started

### Step 1 — Bootstrap Terraform Remote State

Before running Terraform, manually create these AWS resources once:

```bash
# Create S3 bucket for state
aws s3api create-bucket \
  --bucket job-board-tfstate \
  --region eu-west-1 \
  --create-bucket-configuration LocationConstraint=eu-west-1

# Enable versioning
aws s3api put-bucket-versioning \
  --bucket job-board-tfstate \
  --versioning-configuration Status=Enabled

# Create DynamoDB table for state locking
aws dynamodb create-table \
  --table-name job-board-tf-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region eu-west-1
```

### Step 2 — Provision Infrastructure with Terraform

```bash
cd terraform

terraform init
terraform plan
terraform apply -auto-approve

# Get your ECR registry URL from output
terraform output ecr_registry

# Configure kubectl
terraform output -raw kubeconfig_command | bash
```

### Step 3 — Build & Push Docker Images to ECR

```bash
# Set your ECR registry (from terraform output)
export ECR_REGISTRY=<YOUR_ACCOUNT_ID>.dkr.ecr.eu-west-1.amazonaws.com

# Login to ECR
aws ecr get-login-password --region eu-west-1 | \
  docker login --username AWS --password-stdin $ECR_REGISTRY

# Build and push all services
for SERVICE in auth-service job-service application-service frontend; do
  docker build -t $ECR_REGISTRY/job-board/$SERVICE:latest ./services/$SERVICE
  docker push $ECR_REGISTRY/job-board/$SERVICE:latest
  echo "✅ Pushed $SERVICE"
done
```

### Step 4 — Deploy with Helm

```bash
# Install NGINX Ingress Controller
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo update
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  --namespace ingress-nginx --create-namespace

# Deploy the application
helm upgrade --install job-board ./helm/job-board \
  --namespace job-board \
  --create-namespace \
  --set ecrRegistry=$ECR_REGISTRY

# Verify
kubectl get pods -n job-board
kubectl get svc -n job-board
kubectl get ingress -n job-board
kubectl get hpa -n job-board
```

### Step 5 — Get the External URL

```bash
kubectl get ingress -n job-board
# Copy the ADDRESS field — that's your app URL
```

---

## 💻 Local Development (Docker Compose)

Run everything locally without AWS:

```bash
docker-compose up --build
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Auth API | http://localhost:5001 |
| Job API | http://localhost:5002 |
| Application API | http://localhost:5003 |

---

## 🔄 CI/CD Pipeline

The GitHub Actions pipeline triggers on every push to `main`:

```
Push to main
    │
    ├─► Lint (Pylint) — all 3 Flask services in parallel
    │
    ├─► Build Docker images — all 4 services in parallel
    │       └─► Push to ECR (tagged with git SHA + latest)
    │
    └─► Deploy to EKS
            ├─► helm upgrade --install
            ├─► kubectl wait (health checks)
            └─► Verify pods, services, ingress, HPA
```

**Pull Requests** additionally run `terraform plan` to preview infra changes.

### GitHub Secrets Required

| Secret | Description |
|---|---|
| `AWS_ACCESS_KEY_ID` | IAM user access key |
| `AWS_SECRET_ACCESS_KEY` | IAM user secret key |
| `AWS_ACCOUNT_ID` | Your 12-digit AWS account ID |

---

## 📡 API Reference

### Auth Service (`/api/auth`)
| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register (role: jobseeker/employer) |
| POST | `/auth/login` | Login, returns JWT token |
| POST | `/auth/verify` | Verify JWT token |
| GET | `/health` | Health check |

### Job Service (`/api/jobs`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/jobs` | No | List/search jobs |
| GET | `/jobs/:id` | No | Get job detail |
| POST | `/jobs` | Employer | Post a new job |
| PUT | `/jobs/:id` | Employer | Update own job |
| DELETE | `/jobs/:id` | Employer | Delete own job |
| GET | `/jobs/employer/mine` | Employer | My posted jobs |
| GET | `/health` | No | Health check |

### Application Service (`/api/applications`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/applications` | Jobseeker | Apply for a job |
| GET | `/applications/mine` | Jobseeker | My applications |
| GET | `/applications/job/:id` | Employer | Apps for a job |
| PUT | `/applications/:id/status` | Employer | Update app status |
| GET | `/applications/stats` | No | Platform stats |
| GET | `/health` | No | Health check |

---

## 📊 Resume Bullet Points

> Use these when adding this project to your CV:

- Designed and deployed a cloud-native **Job Board Platform** as 4 microservices (Auth, Jobs, Applications, Frontend) on **AWS EKS**, using **Helm charts** with Horizontal Pod Autoscaling (2–6 replicas)
- Provisioned all infrastructure (VPC, subnets, EKS cluster, ECR, IAM roles) using **Terraform** with remote state stored in S3 and DynamoDB locking
- Built a **GitHub Actions CI/CD pipeline** automating lint, Docker build/push to ECR, and zero-downtime Helm deployments with health verification
- Implemented **JWT-based inter-service authentication**, NGINX Ingress routing, liveness/readiness probes, and resource limits across all services

---

## 🧹 Cleanup (Avoid AWS Charges)

```bash
# Remove Kubernetes resources
helm uninstall job-board -n job-board
helm uninstall ingress-nginx -n ingress-nginx

# Destroy AWS infrastructure
cd terraform
terraform destroy -auto-approve
```
