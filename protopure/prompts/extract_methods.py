from typing import List, Optional
from pydantic import BaseModel, Field

class MethodsSection(BaseModel):
    section_title: Optional[str] = Field(
        None,
        description=(
            "Exact title or header of the Methods section as it appears in the paper. "
            "Common variations include 'Methods', 'Materials and Methods', or 'Experimental Procedures'."
        )
    )
    page_numbers: Optional[List[int]] = Field(
        None,
        description=(
            "Zero-based page indices (relative to the PDF) where the Methods section appears. "
            "Useful for locating the section in the document."
        )
    )
    full_text: Optional[str] = Field(
    None,
    description=(
        "The complete text content of the Methods section, extracted as a continuous string."
        )
    )
    subsections: Optional[List[str]] = Field(
        None,
        description=(
            "List of subsection titles within the Methods section, if available (e.g., 'Protein Expression', 'Data Analysis'). "
            "Helps in identifying the structure of the section."
        )
    )
