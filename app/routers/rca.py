"""Root Cause Analysis router for MDS job failures."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import time
from datetime import datetime
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor

# Import from the installed mdlc-mds-agents library
from mdlc.mds.agents import JobFailureAnalysisAgent, JobFailureAnalysis
from mdlc.mds.agents.config import get_settings as get_agent_settings
from mdlc.mds.agents.evaluation_metrics import evaluate_rca
from mdlc.mds.agents.github_connector import GitHubConnector

# Import RCA service settings
from app.config import rca_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rca", tags=["Root Cause Analysis"])


# ==================== Request/Response Models ====================

class RCARequest(BaseModel):
    """Request model for RCA analysis (optional parameters only)."""
    max_iterations: Optional[int] = Field(default=None, ge=1, le=10, description="Maximum retry iterations (uses config default if not provided)")
    github_owner: Optional[str] = Field(default=None, description="GitHub owner/org for quality evaluation (uses config default if not provided)")
    github_repo: Optional[str] = Field(default=None, description="GitHub repository for quality evaluation (uses config default if not provided)")
    github_ref: Optional[str] = Field(default=None, description="Git branch/tag for quality evaluation (uses config default if not provided)")


class RootCauseDetail(BaseModel):
    """Root cause analysis details."""
    primary_failure_reason: str
    contributing_factors: List[str]
    impact_assessment: str


class SolutionDetail(BaseModel):
    """Individual solution recommendation."""
    description: str
    category: str
    confidence: int
    implementation_steps: Optional[List[str]] = None


class RCAResponse(BaseModel):
    """Response model for RCA analysis."""
    job_id: str
    status: str  # "completed" or "failed"

    # Analysis results (when status=completed)
    summary: Optional[str] = None
    error_category: Optional[str] = None
    affected_components: Optional[List[str]] = None
    affected_files: Optional[List[str]] = None
    root_cause: Optional[RootCauseDetail] = None
    immediate_fixes: Optional[List[SolutionDetail]] = None
    code_changes: Optional[List[SolutionDetail]] = None
    configuration_updates: Optional[List[SolutionDetail]] = None
    preventive_measures: Optional[List[SolutionDetail]] = None
    confidence: Optional[int] = None
    missing_info: Optional[str] = None

    # Quality metrics (when status=completed)
    quality_metrics: Optional[Dict[str, Any]] = None

    # Error details (when status=failed)
    error: Optional[Dict[str, Any]] = None

    # Metadata
    execution_time_seconds: float
    timestamp: str


# ==================== Helper Functions ====================

def evaluate_quality(
    result: JobFailureAnalysis,
    job_id: str,
    github_owner: str = None,
    github_repo: str = None,
    github_ref: str = None
) -> Optional[Dict[str, Any]]:
    """
    Evaluate RCA quality metrics.

    Args:
        result: The analysis result
        job_id: Job ID
        github_owner: GitHub organization/owner (uses config default if None)
        github_repo: GitHub repository name (uses config default if None)
        github_ref: Git branch/tag (uses config default if None)

    Returns:
        Dictionary with quality metrics or None if evaluation fails
    """
    if not rca_settings.rca_enable_quality_metrics:
        logger.info("Quality metrics evaluation is disabled in configuration")
        return None

    try:
        # Use configured values if not provided
        github_owner = github_owner or rca_settings.github_owner
        github_repo = github_repo or rca_settings.github_repo
        github_ref = github_ref or rca_settings.github_branch

        logger.info(f"Evaluating quality with GitHub: {github_owner}/{github_repo}@{github_ref}")

        # Build error logs from analysis
        error_logs = result.summary
        if hasattr(result, 'root_cause') and result.root_cause:
            error_logs += "\n\nRoot Cause:\n" + result.root_cause.primary_failure_reason
            if result.root_cause.contributing_factors:
                error_logs += "\n\nContributing Factors:\n"
                error_logs += "\n".join(f"- {factor}" for factor in result.root_cause.contributing_factors)

        # Fetch GitHub file tree if connector is available
        github_files = []
        try:
            github_connector = GitHubConnector()
            github_files = github_connector.get_file_tree(
                owner=github_owner,
                repo=github_repo,
                ref=github_ref
            )
            logger.info(f"Fetched {len(github_files)} files from GitHub for quality evaluation")
        except Exception as e:
            logger.warning(f"Failed to fetch GitHub files: {e}")

        # Known components for validation
        known_components = [
            "Spark", "PySpark", "Dataproc", "YARN", "BigQuery",
            "GCS", "Cloud Storage", "Parquet",
            "DPS", "MDS", "Feature Store",
            "Python", "Java", "Scala",
            "BlockManager", "SparkContext", "Airflow",
        ]

        # Evaluate quality
        metrics = evaluate_rca(
            analysis=result,
            error_logs=error_logs,
            github_file_tree=github_files,
            known_components=known_components,
            print_report=False  # Don't print, we'll return metrics
        )

        # Determine decision
        score = metrics.overall_quality_score
        if score >= 0.85:
            decision = "PASS"
            needs_manual_review = False
        elif score >= 0.70:
            decision = "REVIEW"
            needs_manual_review = True
        else:
            decision = "REJECT"
            needs_manual_review = True

        return {
            "overall_quality_score": metrics.overall_quality_score,
            "factual_accuracy_score": metrics.factual_accuracy_score,
            "actionability_score": metrics.actionability_score,
            "confidence_score": metrics.confidence_score,
            "evidence_strength_score": metrics.evidence_strength_score,
            "depth_score": metrics.depth_score,
            "needs_manual_review": needs_manual_review,
            "quality_decision": decision,
            "verified_files": metrics.verified_files,
            "hallucinated_files": metrics.hallucinated_files,
            "verified_components": metrics.verified_components,
            "unknown_components": metrics.unknown_components,
        }

    except Exception as e:
        logger.error(f"Quality evaluation failed: {e}", exc_info=True)
        return None


# ==================== Endpoints ====================

@router.post("/analyze/{job_id}", response_model=RCAResponse)
async def analyze_job_failure(job_id: str, request: RCARequest = None):
    """
    Analyze a failed MDS job and provide root cause analysis with actionable solutions.

    This endpoint uses AI-powered agents to:
    - Fetch job failure logs
    - Parse and analyze error patterns
    - Identify root causes
    - Generate immediate fixes and preventive measures

    **Path Parameters:**
    - job_id: Failed MDS job ID to analyze (e.g., "mds25120823573284179509c")

    **Request Body (optional):**
    ```json
    {
        "max_iterations": 3,
        "github_owner": "AIML-R",
        "github_repo": "aimldatasetserv",
        "github_ref": "main"
    }
    ```

    **Returns:**
    - Root cause analysis with detailed explanations
    - Immediate fix recommendations
    - Code change suggestions
    - Configuration updates
    - Preventive measures
    - Quality metrics (if enabled)
    """
    start_time = time.time()
    timestamp = datetime.utcnow().isoformat() + "Z"

    # Handle empty request body
    if request is None:
        request = RCARequest()

    # Use configured max_iterations if not provided in request
    max_iterations = request.max_iterations or rca_settings.rca_max_iterations

    logger.info(f"Starting RCA analysis for job_id={job_id}, max_iterations={max_iterations}")

    try:
        # Run agent in thread pool to avoid async/sync conflicts
        # The agent library uses sync LLM clients which conflict with FastAPI's async loop
        loop = asyncio.get_event_loop()

        def run_agent_sync():
            # Initialize agent with configuration
            config = get_agent_settings()  # Uses AGENT_ENV from environment
            agent = JobFailureAnalysisAgent(
                max_iterations=max_iterations,
                config=config
            )
            # Execute analysis
            return agent.analyze(
                job_id=job_id,
                max_iterations=max_iterations
            )

        # Execute in thread pool
        with ThreadPoolExecutor(max_workers=1) as executor:
            result: Optional[JobFailureAnalysis] = await loop.run_in_executor(
                executor, run_agent_sync
            )

        execution_time = time.time() - start_time

        # Handle None result
        if result is None:
            logger.error(f"Analysis returned None for job_id={job_id}")
            return RCAResponse(
                job_id=job_id,
                status="failed",
                execution_time_seconds=round(execution_time, 2),
                timestamp=timestamp,
                error={
                    "error_type": "AnalysisError",
                    "error_message": "Analysis returned no results. This may be due to invalid job_id or system error.",
                }
            )

        # Evaluate quality metrics with configured or request-provided GitHub settings
        logger.info(f"Analysis completed, evaluating quality for job_id={job_id}")
        quality_metrics = evaluate_quality(
            result,
            job_id,
            github_owner=request.github_owner,
            github_repo=request.github_repo,
            github_ref=request.github_ref
        )

        # Convert to response format
        logger.info(f"Analysis completed successfully for job_id={job_id}, time={execution_time:.2f}s")

        return RCAResponse(
            job_id=job_id,
            status="completed",
            summary=result.summary,
            error_category=result.error_category,
            affected_components=result.affected_components,
            affected_files=result.affected_files,
            root_cause=RootCauseDetail(
                primary_failure_reason=result.root_cause.primary_failure_reason,
                contributing_factors=result.root_cause.contributing_factors,
                impact_assessment=result.root_cause.impact_assessment
            ),
            immediate_fixes=[
                SolutionDetail(
                    description=sol.description,
                    category=sol.category,
                    confidence=sol.confidence,
                    implementation_steps=sol.implementation_steps
                )
                for sol in result.solutions.immediate_fixes
            ],
            code_changes=[
                SolutionDetail(
                    description=sol.description,
                    category=sol.category,
                    confidence=sol.confidence,
                    implementation_steps=sol.implementation_steps
                )
                for sol in result.solutions.code_changes
            ],
            configuration_updates=[
                SolutionDetail(
                    description=sol.description,
                    category=sol.category,
                    confidence=sol.confidence,
                    implementation_steps=sol.implementation_steps
                )
                for sol in result.solutions.configuration_updates
            ],
            preventive_measures=[
                SolutionDetail(
                    description=sol.description,
                    category=sol.category,
                    confidence=sol.confidence,
                    implementation_steps=sol.implementation_steps
                )
                for sol in result.solutions.preventive_measures
            ],
            confidence=result.reflection.confidence,
            missing_info=result.reflection.missing_info,
            quality_metrics=quality_metrics,
            execution_time_seconds=round(execution_time, 2),
            timestamp=timestamp
        )

    except Exception as e:
        execution_time = time.time() - start_time
        logger.error(f"Analysis failed for job_id={job_id}: {str(e)}", exc_info=True)

        return RCAResponse(
            job_id=job_id,
            status="failed",
            execution_time_seconds=round(execution_time, 2),
            timestamp=timestamp,
            error={
                "error_type": type(e).__name__,
                "error_message": str(e),
            }
        )


@router.get("/health")
async def rca_health_check():
    """
    Health check for RCA service.

    Verifies that the agent library is properly configured.
    """
    try:
        # Try to get agent settings
        config = get_agent_settings()

        return {
            "status": "healthy",
            "service": "RCA Service",
            "agent_library_version": "0.3.0.dev0+gitecff8a0",
            "environment": rca_settings.service_environment,
            "github_config": {
                "owner": rca_settings.github_owner,
                "repo": rca_settings.github_repo,
                "branch": rca_settings.github_branch,
            },
            "rca_config": {
                "max_iterations": rca_settings.rca_max_iterations,
                "quality_metrics_enabled": rca_settings.rca_enable_quality_metrics,
            },
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }


@router.get("/config")
async def get_rca_config():
    """
    Get current RCA service configuration.

    Returns the active configuration settings (safe for display).
    """
    return {
        "service": rca_settings.service_name,
        "environment": rca_settings.service_environment,
        "configuration": rca_settings.get_info(),
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
