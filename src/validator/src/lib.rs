use regorus::Engine;
use serde::Serialize;
use wasm_bindgen::prelude::*;

const JOB_POLICY: &str = include_str!("../policies/job.rego");

#[derive(Serialize)]
pub struct ValidationError {
    pub errors: Vec<String>,
}

#[derive(Serialize)]
#[serde(tag = "status")]
pub enum ValidateResult {
    #[serde(rename = "valid")]
    Valid,
    #[serde(rename = "invalid")]
    Invalid(ValidationError),
}

fn fail(msg: &str) -> String {
    serde_json::to_string(&ValidateResult::Invalid(ValidationError {
        errors: vec![msg.to_string()],
    }))
    .unwrap_or_else(|_| r#"{"status":"invalid","errors":["serialization failed"]}"#.to_string())
}

#[wasm_bindgen]
pub fn validate(payload_json: &str) -> String {
    let mut engine = Engine::new();

    if let Err(e) = engine.add_policy("job.rego".to_string(), JOB_POLICY.to_string()) {
        return fail(&format!("policy load failed: {e}"));
    }

    if let Err(e) = engine.set_input_json(payload_json) {
        return fail(&format!("invalid input json: {e}"));
    }

    let results = match engine.eval_query("data.job.deny".to_string(), false) {
        Ok(r) => r,
        Err(e) => return fail(&format!("policy evaluation failed: {e}")),
    };

    let deny_value = results
        .result
        .first()
        .and_then(|r| r.expressions.first())
        .map(|e| e.value.clone());

    let errors = match deny_value {
        Some(val) => {
            let json_str = match val.to_json_str() {
                Ok(s) => s,
                Err(_) => return fail("failed to serialize deny results"),
            };
            if json_str == "[]" || json_str == "null" || json_str == "false" {
                return serde_json::to_string(&ValidateResult::Valid)
                    .unwrap_or_else(|_| fail("serialization failed"));
            }
            parse_deny_messages(&json_str)
        }
        None => vec!["policy returned no result".to_string()],
    };

    serde_json::to_string(&ValidateResult::Invalid(ValidationError { errors }))
        .unwrap_or_else(|_| fail("serialization failed"))
}

fn parse_deny_messages(json: &str) -> Vec<String> {
    if let Ok(vec) = serde_json::from_str::<Vec<String>>(json) {
        return vec;
    }
    if let Ok(val) = serde_json::from_str::<serde_json::Value>(json) {
        if val.is_string() {
            return vec![val.as_str().unwrap_or("unknown").to_string()];
        }
        if val.is_array() {
            return val
                .as_array()
                .unwrap()
                .iter()
                .filter_map(|v| v.as_str().map(String::from))
                .collect();
        }
    }
    vec!["unexpected policy result format".to_string()]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn valid_payload() {
        let result = validate(r#"{"external_id":"e1","type":"generate-report","payload":{}}"#);
        assert!(result.contains(r#""status":"valid""#), "got: {result}");
    }

    #[test]
    fn missing_external_id() {
        let result = validate(r#"{"type":"generate-report","payload":{}}"#);
        assert!(result.contains("external_id is required"), "got: {result}");
    }

    #[test]
    fn missing_type() {
        let result = validate(r#"{"external_id":"e1","payload":{}}"#);
        assert!(result.contains("type is required"), "got: {result}");
    }

    #[test]
    fn send_email_without_to() {
        let result = validate(r#"{"external_id":"e1","type":"send-email","payload":{}}"#);
        assert!(
            result.contains("payload.to is required when type is send-email"),
            "got: {result}"
        );
    }

    #[test]
    fn export_csv_high_priority() {
        let result =
            validate(r#"{"external_id":"e1","type":"export-csv","priority":10,"payload":{}}"#);
        assert!(
            result.contains("export-csv does not accept priority above 8"),
            "got: {result}"
        );
    }

    #[test]
    fn invalid_json() {
        let result = validate("not json");
        assert!(result.contains("invalid input json"), "got: {result}");
    }

    #[test]
    fn valid_send_email_with_to() {
        let result = validate(
            r#"{"external_id":"e1","type":"send-email","payload":{"to":"user@example.com"}}"#,
        );
        assert!(result.contains(r#""status":"valid""#), "got: {result}");
    }

    #[test]
    fn empty_input() {
        let result = validate("{}");
        assert!(result.contains("external_id is required"), "got: {result}");
        assert!(result.contains("type is required"), "got: {result}");
    }
}
