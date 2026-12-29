"""Cohort data shared by several test modules."""

#: The example cohort of the README and the example notebook.
EXAMPLE = [
    {
        "heading": "Registered Patients",
        "description": "Total patients registered in database",
        "N": 350,
    },
    {
        "heading": "Screening",
        "description": "Underwent initial screening",
        "N": 150,
        "exclusion_description": "Did not meet inclusion criteria",
    },
    {
        "heading": "Eligible",
        "description": "Medically cleared for procedure",
        "N": 120,
        "exclusion_description": "Declined to participate / Lost to follow-up",
    },
    {
        "heading": "Final Analysis",
        "N": 115,
        "exclusion_description": "Data incomplete",
    },
]
