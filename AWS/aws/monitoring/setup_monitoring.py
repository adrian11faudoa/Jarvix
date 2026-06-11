"""
JARVIX — AWS Monitoring Setup
Creates CloudWatch alarms, dashboards, and log insights queries
Run once after Terraform deployment: python aws/monitoring/setup.py
"""

import boto3
import json
import sys

AWS_REGION = "us-east-1"
NAME_PREFIX = "jarvix-production"


def create_alarms(cw, ecs_cluster, ecs_service, rds_id, redis_id, ollama_instance_id):
    """Create CloudWatch alarms for all JARVIX components"""

    alarms = [
        # ── ECS App ────────────────────────────
        {
            "AlarmName": f"{NAME_PREFIX}-ecs-high-cpu",
            "AlarmDescription": "ECS CPU > 80%",
            "MetricName": "CPUUtilization",
            "Namespace": "AWS/ECS",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 2,
            "Threshold": 80.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "Dimensions": [
                {"Name": "ClusterName", "Value": ecs_cluster},
                {"Name": "ServiceName", "Value": ecs_service},
            ],
        },
        {
            "AlarmName": f"{NAME_PREFIX}-ecs-high-mem",
            "AlarmDescription": "ECS Memory > 85%",
            "MetricName": "MemoryUtilization",
            "Namespace": "AWS/ECS",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 2,
            "Threshold": 85.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "Dimensions": [
                {"Name": "ClusterName", "Value": ecs_cluster},
                {"Name": "ServiceName", "Value": ecs_service},
            ],
        },
        {
            "AlarmName": f"{NAME_PREFIX}-ecs-task-count",
            "AlarmDescription": "ECS running task count < 1",
            "MetricName": "RunningTaskCount",
            "Namespace": "ECS/ContainerInsights",
            "Statistic": "Average",
            "Period": 60,
            "EvaluationPeriods": 3,
            "Threshold": 1.0,
            "ComparisonOperator": "LessThanThreshold",
            "Dimensions": [
                {"Name": "ClusterName", "Value": ecs_cluster},
                {"Name": "ServiceName", "Value": ecs_service},
            ],
            "TreatMissingData": "breaching",
        },
        # ── ALB ────────────────────────────────
        {
            "AlarmName": f"{NAME_PREFIX}-alb-5xx",
            "AlarmDescription": "ALB 5xx errors > 10/min",
            "MetricName": "HTTPCode_Target_5XX_Count",
            "Namespace": "AWS/ApplicationELB",
            "Statistic": "Sum",
            "Period": 60,
            "EvaluationPeriods": 2,
            "Threshold": 10,
            "ComparisonOperator": "GreaterThanThreshold",
            "TreatMissingData": "notBreaching",
        },
        {
            "AlarmName": f"{NAME_PREFIX}-alb-high-latency",
            "AlarmDescription": "ALB P99 latency > 5s",
            "MetricName": "TargetResponseTime",
            "Namespace": "AWS/ApplicationELB",
            "ExtendedStatistic": "p99",
            "Period": 300,
            "EvaluationPeriods": 2,
            "Threshold": 5.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "TreatMissingData": "notBreaching",
        },
        # ── RDS ────────────────────────────────
        {
            "AlarmName": f"{NAME_PREFIX}-rds-high-cpu",
            "AlarmDescription": "RDS CPU > 80%",
            "MetricName": "CPUUtilization",
            "Namespace": "AWS/RDS",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 2,
            "Threshold": 80.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "Dimensions": [{"Name": "DBInstanceIdentifier", "Value": rds_id}],
        },
        {
            "AlarmName": f"{NAME_PREFIX}-rds-low-storage",
            "AlarmDescription": "RDS free storage < 5GB",
            "MetricName": "FreeStorageSpace",
            "Namespace": "AWS/RDS",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 1,
            "Threshold": 5 * 1024**3,  # 5GB in bytes
            "ComparisonOperator": "LessThanThreshold",
            "Dimensions": [{"Name": "DBInstanceIdentifier", "Value": rds_id}],
        },
        # ── Redis ──────────────────────────────
        {
            "AlarmName": f"{NAME_PREFIX}-redis-high-memory",
            "AlarmDescription": "Redis memory > 80%",
            "MetricName": "DatabaseMemoryUsagePercentage",
            "Namespace": "AWS/ElastiCache",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 2,
            "Threshold": 80.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "Dimensions": [{"Name": "ReplicationGroupId", "Value": redis_id}],
        },
        # ── Ollama EC2 ─────────────────────────
        {
            "AlarmName": f"{NAME_PREFIX}-ollama-high-cpu",
            "AlarmDescription": "Ollama EC2 CPU > 95%",
            "MetricName": "CPUUtilization",
            "Namespace": "AWS/EC2",
            "Statistic": "Average",
            "Period": 300,
            "EvaluationPeriods": 3,
            "Threshold": 95.0,
            "ComparisonOperator": "GreaterThanThreshold",
            "Dimensions": [{"Name": "InstanceId", "Value": ollama_instance_id}],
        },
        {
            "AlarmName": f"{NAME_PREFIX}-ollama-status-check",
            "AlarmDescription": "Ollama EC2 instance status check failed",
            "MetricName": "StatusCheckFailed",
            "Namespace": "AWS/EC2",
            "Statistic": "Maximum",
            "Period": 60,
            "EvaluationPeriods": 3,
            "Threshold": 1.0,
            "ComparisonOperator": "GreaterThanOrEqualToThreshold",
            "Dimensions": [{"Name": "InstanceId", "Value": ollama_instance_id}],
        },
    ]

    created = 0
    for alarm in alarms:
        try:
            cw.put_metric_alarm(**alarm)
            print(f"  ✓ {alarm['AlarmName']}")
            created += 1
        except Exception as e:
            print(f"  ✗ {alarm['AlarmName']}: {e}")

    return created


def create_dashboard(cw, ecs_cluster, ecs_service, rds_id):
    """Create CloudWatch dashboard for JARVIX"""

    dashboard = {
        "widgets": [
            # Title
            {
                "type": "text",
                "x": 0, "y": 0, "width": 24, "height": 2,
                "properties": {
                    "markdown": f"# JARVIX Monitoring Dashboard\n**Environment:** {NAME_PREFIX}"
                }
            },
            # ECS CPU
            {
                "type": "metric",
                "x": 0, "y": 2, "width": 8, "height": 6,
                "properties": {
                    "title": "ECS CPU Utilization",
                    "metrics": [[
                        "AWS/ECS", "CPUUtilization",
                        "ClusterName", ecs_cluster,
                        "ServiceName", ecs_service,
                        {"stat": "Average", "period": 60}
                    ]],
                    "view": "timeSeries",
                    "yAxis": {"left": {"min": 0, "max": 100}},
                    "annotations": {
                        "horizontal": [{"value": 80, "color": "#ff6961", "label": "Alarm"}]
                    }
                }
            },
            # ECS Memory
            {
                "type": "metric",
                "x": 8, "y": 2, "width": 8, "height": 6,
                "properties": {
                    "title": "ECS Memory Utilization",
                    "metrics": [[
                        "AWS/ECS", "MemoryUtilization",
                        "ClusterName", ecs_cluster,
                        "ServiceName", ecs_service,
                        {"stat": "Average", "period": 60}
                    ]],
                    "view": "timeSeries",
                    "yAxis": {"left": {"min": 0, "max": 100}}
                }
            },
            # ALB Request Count
            {
                "type": "metric",
                "x": 16, "y": 2, "width": 8, "height": 6,
                "properties": {
                    "title": "ALB Request Count",
                    "metrics": [
                        ["AWS/ApplicationELB", "RequestCount", {"stat": "Sum", "period": 60}],
                        ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", {"stat": "Sum", "color": "#ff6961"}],
                        ["AWS/ApplicationELB", "HTTPCode_Target_4XX_Count", {"stat": "Sum", "color": "#ffcc00"}],
                    ],
                    "view": "timeSeries"
                }
            },
            # RDS CPU
            {
                "type": "metric",
                "x": 0, "y": 8, "width": 8, "height": 6,
                "properties": {
                    "title": "RDS CPU & Connections",
                    "metrics": [
                        ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", rds_id,
                         {"stat": "Average", "period": 60}],
                        ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", rds_id,
                         {"stat": "Average", "period": 60, "yAxis": "right"}],
                    ],
                    "view": "timeSeries"
                }
            },
            # ALB Latency
            {
                "type": "metric",
                "x": 8, "y": 8, "width": 8, "height": 6,
                "properties": {
                    "title": "Response Time (p50/p99)",
                    "metrics": [
                        ["AWS/ApplicationELB", "TargetResponseTime",
                         {"stat": "p50", "period": 60, "label": "p50"}],
                        ["AWS/ApplicationELB", "TargetResponseTime",
                         {"stat": "p99", "period": 60, "label": "p99", "color": "#ff6961"}],
                    ],
                    "view": "timeSeries"
                }
            },
            # Log errors
            {
                "type": "log",
                "x": 16, "y": 8, "width": 8, "height": 6,
                "properties": {
                    "title": "Recent Errors",
                    "query": f"SOURCE '/ecs/{NAME_PREFIX}/app' | fields @timestamp, @message | filter @message like /ERROR/ | sort @timestamp desc | limit 20",
                    "view": "table"
                }
            },
        ]
    }

    try:
        cw.put_dashboard(
            DashboardName=f"{NAME_PREFIX}-dashboard",
            DashboardBody=json.dumps(dashboard)
        )
        print(f"  ✓ Dashboard: {NAME_PREFIX}-dashboard")
    except Exception as e:
        print(f"  ✗ Dashboard: {e}")


def create_log_insights_queries(logs):
    """Create saved CloudWatch Logs Insights queries"""

    queries = [
        {
            "name": "JARVIX - Error Rate",
            "query": f"SOURCE '/ecs/{NAME_PREFIX}/app' | fields @timestamp, @message | filter @message like /ERROR/ | stats count() as errorCount by bin(5m) | sort @timestamp desc",
        },
        {
            "name": "JARVIX - Slow Requests (>2s)",
            "query": f"SOURCE '/ecs/{NAME_PREFIX}/app' | fields @timestamp, @message | filter @message like /rt=/ | parse @message 'rt=*' as responseTime | filter responseTime > 2 | sort responseTime desc | limit 50",
        },
        {
            "name": "JARVIX - Active Models",
            "query": f"SOURCE '/ecs/{NAME_PREFIX}/app' | fields @timestamp, @message | filter @message like /model/ | stats count() as uses by model | sort uses desc",
        },
        {
            "name": "JARVIX - Voice Activity",
            "query": f"SOURCE '/ecs/{NAME_PREFIX}/app' | filter @message like /transcribe|speak|voice/ | stats count() by bin(1h)",
        },
    ]

    for q in queries:
        try:
            logs.put_query_definition(
                name=q["name"],
                queryString=q["query"],
            )
            print(f"  ✓ Query: {q['name']}")
        except Exception as e:
            print(f"  ✗ Query {q['name']}: {e}")


def main():
    print("\n╔══════════════════════════════════════╗")
    print("║   JARVIX CloudWatch Monitoring Setup  ║")
    print("╚══════════════════════════════════════╝\n")

    cw = boto3.client("cloudwatch", region_name=AWS_REGION)
    logs = boto3.client("logs", region_name=AWS_REGION)
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    ecs = boto3.client("ecs", region_name=AWS_REGION)

    # Discover resources
    print("🔍 Discovering resources...")

    ecs_cluster = f"{NAME_PREFIX}-cluster"
    ecs_service = f"{NAME_PREFIX}-service"
    rds_id = f"{NAME_PREFIX}-postgres"
    redis_id = f"{NAME_PREFIX}-redis"

    # Find Ollama EC2
    instances = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Name", "Values": [f"{NAME_PREFIX}-ollama-gpu"]},
            {"Name": "instance-state-name", "Values": ["running"]},
        ]
    )
    ollama_id = "i-placeholder"
    if instances["Reservations"]:
        ollama_id = instances["Reservations"][0]["Instances"][0]["InstanceId"]
        print(f"  ✓ Ollama EC2: {ollama_id}")

    # Create alarms
    print("\n📊 Creating CloudWatch Alarms...")
    n = create_alarms(cw, ecs_cluster, ecs_service, rds_id, redis_id, ollama_id)
    print(f"  Created {n} alarms")

    # Create dashboard
    print("\n📈 Creating Dashboard...")
    create_dashboard(cw, ecs_cluster, ecs_service, rds_id)

    # Create log queries
    print("\n🔎 Creating Log Insights Queries...")
    create_log_insights_queries(logs)

    print(f"\n✅ Monitoring setup complete!")
    print(f"   Dashboard: https://{AWS_REGION}.console.aws.amazon.com/cloudwatch/home?region={AWS_REGION}#dashboards:name={NAME_PREFIX}-dashboard")


if __name__ == "__main__":
    main()
