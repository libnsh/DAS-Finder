from dataclasses import dataclass

@dataclass
class ApiUsage:
    service: str = "OpenAlex"
    requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    retries: int = 0
    records_received: int = 0
    reported_cost_usd: float = 0.0

    def record_success(self, response_json: dict):
        self.requests += 1
        self.successful_requests += 1
        results = response_json.get("results") or []
        self.records_received += len(results)
        self.reported_cost_usd += float((response_json.get("meta") or {}).get("cost_usd") or 0)

    def record_failure(self):
        self.requests += 1
        self.failed_requests += 1
