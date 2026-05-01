package job

import future.keywords.if
import future.keywords.in

default deny := set()

deny contains msg if {
	not input.external_id
	msg := "external_id is required"
}

deny contains msg if {
	not input.type
	msg := "type is required"
}

deny contains msg if {
	input.type == "send-email"
	not input.payload.to
	msg := "payload.to is required when type is send-email"
}

deny contains msg if {
	input.type == "export-csv"
	input.priority > 8
	msg := "export-csv does not accept priority above 8"
}

deny contains msg if {
	input.payload.start_date
	input.payload.end_date
	input.payload.end_date < input.payload.start_date
	msg := "end_date must be after start_date"
}

deny contains msg if {
	count(input.payload) > 50
	msg := "payload exceeds maximum of 50 properties"
}
