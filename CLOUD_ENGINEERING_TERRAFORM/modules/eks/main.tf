resource "aws_eks_cluster" "this" {
  name = var.name
  role_arn = var.cluster_role
  version = var.kubernetes_version
  enabled_cluster_log_types = ["api", "audit", "authenticator"]
  access_config {
    authentication_mode = "API_AND_CONFIG_MAP"
    bootstrap_cluster_creator_admin_permissions = true
  }
  vpc_config {
    subnet_ids = var.subnets
    endpoint_private_access = true
    endpoint_public_access = true
    public_access_cidrs = [var.operator_cidr]
  }
  upgrade_policy { support_type = "STANDARD" }
}
resource "aws_eks_node_group" "zone" {
  count = 2
  cluster_name = aws_eks_cluster.this.name
  node_group_name = "${var.name}-zone-${count.index + 1}"
  node_role_arn = var.node_role
  subnet_ids = [var.subnets[count.index]]
  instance_types = [var.instance_type]
  ami_type = "AL2023_x86_64_STANDARD"
  capacity_type = "ON_DEMAND"
  disk_size = 20
  scaling_config {
    desired_size = 1
    min_size = 1
    max_size = var.node_max_per_zone
  }
  update_config { max_unavailable = 1 }
}
