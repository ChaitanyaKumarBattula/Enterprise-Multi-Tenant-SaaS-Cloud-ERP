output "name" {
  value = aws_eks_cluster.this.name
}
output "security_group" {
  value = aws_eks_cluster.this.vpc_config[0].cluster_security_group_id
}
output "asg_names" {
  value = [for ng in aws_eks_node_group.zone : ng.resources[0].autoscaling_groups[0].name]
}
output "node_groups" {
  value = aws_eks_node_group.zone[*].node_group_name
}
