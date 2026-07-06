from datetime import datetime


class ExplainabilityService:
    """Generates human-readable explanations for AI actions
    and logs them to the execution history.
    """

    @staticmethod
    def build_explanation(agent, action, reason, confidence):
        """Build a standardized explanation string."""
        if not reason:
            reason = "No explanation provided."
        return (
            f"Action performed by {agent.name}\n"
            f"Action: {action}\n"
            f"Reason: {reason}\n"
            f"Confidence: {confidence:.1f}%"
        )

    @staticmethod
    def log_execution(
        env, agent, action, reason="", confidence=0.0,
        res_model="", res_id=0, prompt=None,
        provider=None, model_used="",
        tokens_in=0, tokens_out=0, cost=0.0,
        success=True, error_message="",
    ):
        """Create an execution record in ai.execution."""
        execution = env["ai.execution"].create({
            "agent_id": agent.id,
            "action": action,
            "reason": reason,
            "confidence": confidence,
            "res_model": res_model,
            "res_id": res_id,
            "prompt_id": prompt.id if prompt else False,
            "provider_id": provider.id if provider else False,
            "model_used": model_used,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost": cost,
            "success": success,
            "error_message": error_message,
        })

        if provider and (tokens_in or tokens_out):
            env["ai.provider.log"].create({
                "provider_id": provider.id,
                "date": datetime.now(),
                "model": model_used,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "cost": cost,
                "execution_id": execution.id,
            })

        return execution
