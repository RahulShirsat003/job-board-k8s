variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "eu-west-1"   # Ireland — closest to Dublin
}

variable "project_name" {
  description = "Project name used for resource tagging"
  type        = string
  default     = "job-board"
}

variable "cluster_name" {
  description = "EKS cluster name"
  type        = string
  default     = "job-board-eks"
}

variable "node_instance_type" {
  description = "EC2 instance type for EKS worker nodes"
  type        = string
  default     = "t3.medium"   # Cost-effective for a portfolio project
}
