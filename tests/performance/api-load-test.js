import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";

const baseUrl = __ENV.BASE_URL || "http://127.0.0.1:8791";
const isLocal = /^(http:\/\/)?(127\.0\.0\.1|localhost)(:\d+)?$/i.test(baseUrl);

if (!isLocal && __ENV.ALLOW_PRODUCTION_LOAD !== "true") {
	throw new Error("Refusing non-local load test. Set ALLOW_PRODUCTION_LOAD=true only with explicit approval.");
}

export const options = {
	stages: [
		{ duration: __ENV.RAMP || "5s", target: Number(__ENV.VUS || 5) },
		{ duration: __ENV.DURATION || "20s", target: Number(__ENV.VUS || 5) },
		{ duration: "5s", target: 0 },
	],
	thresholds: {
		http_req_failed: ["rate<0.01"],
		http_req_duration: ["p(95)<750"],
	},
};

const failures = new Rate("business_failures");
const marketplaceLatency = new Trend("marketplace_latency", true);

export default function () {
	const health = http.get(`${baseUrl}/health`);
	failures.add(!check(health, { "health 200": (response) => response.status === 200 }));
	const marketplace = http.get(`${baseUrl}/api/marketplace/courses`);
	marketplaceLatency.add(marketplace.timings.duration);
	failures.add(!check(marketplace, { "marketplace 200": (response) => response.status === 200 }));
	sleep(1);
}
