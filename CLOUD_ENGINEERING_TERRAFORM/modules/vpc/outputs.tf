output "id" {
  value = aws_vpc.this.id
}
output "public_subnets" {
  value = aws_subnet.public[*].id
  depends_on = [aws_route_table_association.public]
}
output "data_subnets" {
  value = aws_subnet.data[*].id
  depends_on = [aws_route_table_association.data]
}
output "zones" {
  value = aws_subnet.public[*].availability_zone
}
