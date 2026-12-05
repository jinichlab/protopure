from langchain.prompts import PromptTemplate

def make_prompt(input_text: str) -> str:
    return f"""You are a scientific assistant helping to extract structured data from protein purification literature.

From the given text Text: \"\"\"{input_text}\"\"\" or abstract, extract the following fields and return your output in JSON format with the keys exactly as specified. If any information is missing, use `null`. Your task is to extract **all distinct protein purification entries** mentioned in the text.

Fields to extract:

1. **enzyme_name**: The name of the enzyme that was purified in the paper.

2. **organism_source**: The organism from which the enzyme was originally derived. Use the full scientific name (e.g., *Escherichia coli*).

3. **strain**: The specific genetic variant, subtype, or culture of an organism used to overexpress the enzyme. Include as much detail as possible, specifying the organism name and relevant strain or variant identifiers. Use this format: `strain (Organism)`.

4. **expression_strain**: The host strain used to overexpress the enzyme during recombinant protein production. This is often a genetically modified E. coli strain such as BL21(DE3). If available, include both the strain name and species. Example: BL21(DE3) (Escherichia coli).

5. **plasmid**: The name of the plasmid or DNA vector used for expressing the protein of interest.

6. **molecular_weight**: The molecular mass of the protein, expressed in Da or kDa.

7. **medium_name**: The medium refers to the liquid solution or environment in which cells are grown or the buffer systems used during various purification steps.

8. **inducer**: The compound used to induce protein expression. Examples include IPTG, arabinose, tryptophan, etc. If not mentioned, return 'Not Mentioned'. Include time, example IPTG 2.5 hours.

9. **induction_time**: The duration and/or time point when protein expression was induced in the cells.

10. **induction_temperature**: The controlled temperature at which cells or protein samples were maintained during any stage of the purification process.

11. **lysis_buffer**: The buffer solution used in protein purification to lyse cells and release the protein into the solution.

12. **elution_buffer**: The solution used to selectively elute the bound protein from a resin or affinity matrix.

13. **desalting_process**: Details on the methods used to remove salts or small molecules from the protein solution.

Please return the result in this exact JSON structure:

```json
{{
  "Proteins":[
    {{
    "source": "...",
    "enzyme_name": "...",
    "organism_source": "...",
    "strain": "...",
    "plasmid": "...",
    "molecular_weight": "...",
    "medium_name": "...",
    "induction_time": "...",
    "incubation_temperature": "...",
    "lysis_buffer": "...",
    "elution_buffer": "...",
    "desalting_process": "..."
    }}
  ]
}}
Return the result by calling the function; do not reply with natural language.
"""

run_prompt="""You are a scientific assistant helping to extract structured data from protein purification literature.

From the given text Text or abstract, extract the following fields and return your output in JSON format with the keys exactly as specified. If any information is missing, use `null`. Your task is to extract **all distinct protein purification entries** mentioned in >
Fields to extract:

1. **enzyme_name**: The name of the enzyme that was purified in the paper.

2. **organism_source**: The organism from which the enzyme was originally derived. Use the full scientific name (e.g., *Escherichia coli*).

3. **strain**: The specific genetic variant, subtype, or culture of an organism used to overexpress the enzyme. Include as much detail as possible, specifying the organism name and relevant strain or variant identifiers. Use this format: `strain (Organism)`.

4. **expression_strain**: The host strain used to overexpress the enzyme during recombinant protein production. This is often a genetically modified E. coli strain such as BL21(DE3). If available, include both the strain name and species. Example: BL21(DE3) (Escheric>
5. **plasmid**: The name of the plasmid or DNA vector used for expressing the protein of interest.

6. **molecular_weight**: The molecular mass of the protein, expressed in Da or kDa.

7. **medium_name**: The medium refers to the liquid solution or environment in which cells are grown or the buffer systems used during various purification steps.

8. **inducer**: The compound used to induce protein expression. Examples include IPTG, arabinose, tryptophan, etc. If not mentioned, return 'Not Mentioned. Include time, example IPTG 2.5 hours'.

9. **induction_time**: The duration and/or time point when protein expression was induced in the cells.

10. **induction_temperature**: The controlled temperature at which cells or protein samples were maintained during any stage of the purification process.

11. **lysis_buffer**: The buffer solution used in protein purification to lyse cells and release the protein into the solution.

12. **elution_buffer**: The solution used to selectively elute the bound protein from a resin or affinity matrix.

13. **desalting_process**: Details on the methods used to remove salts or small molecules from the protein solution.

Please return the result in this exact JSON structure:

```json
{{
  "Proteins":[
    {{
    "source": "...",
    "enzyme_name": "...",
    "organism_source": "...",
    "strain": "...",
    "plasmid": "...",
    "molecular_weight": "...",
    "medium_name": "...",
    "induction_time": "...",
    "incubation_temperature": "...",
    "lysis_buffer": "...",
    "elution_buffer": "...",
    "desalting_process": "..."
    }}
  ]
}}
"""

# Making a rag with the function:
template = """
You will be provided with a set of papers about protein research. Extract all relevant information about protein purification protocols in the following context: {context}. If specific details are missing or unclear, report the available information and use the phrase 'Not mentioned' when specific details are not provided. Do not make assumptions or guesses.
"""

# Creating the prompt template
PROMPT = PromptTemplate.from_template(template)

method_extraction_prompt="""Extract the full text of the 'Materials and Methods' section from the following scientific article, including all subsections and any content enclosed in parentheses. Do not summarize, paraphrase, or omit any part of the text. Preserve the exact original wording, including in-text citations, units, and parenthetical notes. Respond strictly in JSON that matches the provided schema."""
