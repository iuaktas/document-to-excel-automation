EXTRACTION_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        field: {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "value": {
                            "anyOf": [
                                {"type": "number"},
                                {"type": "string"},
                                {"type": "null"},
                            ]
                        },
                        "unit": {"type": ["string", "null"]},
                        "source_text": {"type": ["string", "null"]},
                        "page": {"type": ["integer", "null"], "minimum": 1},
                        "confidence": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 1,
                        },
                        "review_status": {
                            "type": "string",
                            "enum": ["accepted", "review"],
                        },
                    },
                    "required": [
                        "value",
                        "unit",
                        "source_text",
                        "page",
                        "confidence",
                        "review_status",
                    ],
                },
            ]
        }
        for field in [
            "product",
            "manufacturer",
            "temperature_min",
            "temperature_max",
            "temperature_operating",
            "temperature_design",
            "pressure_operating",
            "pressure_design",
            "flow_rate",
        ]
    },
    "required": [
        "product",
        "manufacturer",
        "temperature_min",
        "temperature_max",
        "temperature_operating",
        "temperature_design",
        "pressure_operating",
        "pressure_design",
        "flow_rate",
    ],
}
