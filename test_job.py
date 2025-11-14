#!/usr/bin/env python3
"""
Simple test script to verify the job orchestration system is working.
"""

import asyncio
from temporalio.client import Client
from src.models.models import JobInput
from src.workflows.workflows import JobWorkflow


async def test_job():
    # Connect to the Temporal server
    client = await Client.connect("localhost:7233", namespace="default")
    
    # Create a sample job
    job_input = JobInput(
        job_id="test-job-123",
        type="test-job",
        payload={"test": "data", "value": 42}
    )
    
    print("Starting test job...")
    # Start the workflow
    handle = await client.start_workflow(
        JobWorkflow.run,
        job_input,
        id=job_input.job_id,
        task_queue="job-task-queue"
    )
    
    print(f"Job started successfully! Workflow ID: {handle.id}")
    
    # Wait for the job to complete
    result = await handle.result()
    print(f"Job completed with result: {result}")
    
    # Also test querying the state directly
    state = await handle.query(JobWorkflow.get_state)
    print(f"Job state: {state}")
    
    status = await handle.query(JobWorkflow.get_status)
    print(f"Job status: {status}")


if __name__ == "__main__":
    asyncio.run(test_job())