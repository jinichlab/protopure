from typing import List, Optional
from pydantic import BaseModel, Field

class ProteinPurification(BaseModel):
    """Data model for the purification conditions of a protein"""
    #source: Optional[str] = Field(description="PubMed ID or metadata from where the information is sourced. Provide only the numeric ID without any extensions")
    enzyme_name: Optional[str] = Field(None, description="The name of the enzyme that was purified in the paper")
    organism_source: Optional[str] = Field(None, description="The organism from which the enzyme was originally derived. Use the full scientific name (e.g., Escherichia coli).")
    strain: Optional[str] = Field(None, description=("The specific strain, subtype, or culture of the organism from which the enzyme was originally derived. Include as much detail as possible. Format: strain (Organism), e.g., PAO1 (Pseudomonas aeruginosa)."))
    expression_strain: Optional[str] = Field(None, description=("The host strain used to overexpress the enzyme during recombinant protein production. This is often a genetically modified E. coli strain such as BL21(DE3). If available, include both the strain name and species. Example: BL21(DE3) (Escherichia coli)."))
    plasmid: Optional[str] = Field(None, description="The name of the plasmid or DNA vector used for expressing the protein of interest.")
    # cellular_localization: str = Field(description="specific location within the cell where the protein of interest is found ")
    #isoelectric_point: str = Field(description="The pH at which a protein or molecule carries no net electrical charge")
    molecular_weight: Optional[str] = Field(None, description="The molecular mass of the protein, expressed in Da or kDa.")
    medium_name: Optional[str] = Field(None, description="The medium refers to the liquid solution or environment in which cells are grown or the buffer systems used during various purification steps")
    inducer: Optional[str] = Field(None, description=("The compound used to induce protein expression. Examples include IPTG, arabinose, tryptophan, etc. If not mentioned, return 'Not Mentioned. Include time, example IPTG 2.5 hours"))
    induction_temperature: Optional[str] = Field(None, description="The controlled temperature at which cells or protein samples are maintained during various stages of the purification process")
    lysis_buffer: Optional[str] = Field(None, description="The buufer solution used in protein purification to break open (lyse) cells, releasing their contents, including the protein of interest, into the solution")
    elution_buffer: Optional[str] = Field(None, description="The solution used in protein purification to selectively release the bound protein of interest from a chromatography resin or affinity matrix during the elution step of the purification process")
    # salt_extension_buffer: str = Field(description="a solution to gradually increase the salt concentration and thereby progressively elute proteins bound to the resin based on their charge")
    desalting_process: Optional[str] = Field(None, description="Details on methods used for removing salts or small molecules from the protein solution")

class InformationProteins(BaseModel):
    """Data model for a protein"""
    proteins: List[ProteinPurification] = Field(description="List of info about proteins")
