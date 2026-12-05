#!/usr/bin/env bash
#
# Re-fetch the six UniProt selection tables that define the application
# corpora.  They already ship in data/uniprot/; this script exists so the
# selection is reproducible and can be refreshed against a newer release.
#
# NOTE: UniProt grows, so a fresh download will not be byte-identical to the
# shipped tables.  reproducibility/input_checksums.csv records the versions the paper used.

source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

DEST="${1:-$OUT/uniprot_tables}"
mkdirs "$DEST"
FIELDS="accession,reviewed,id,protein_name,gene_names,organism_name,length,lit_doi_id,lit_pubmed_id"
BASE="https://rest.uniprot.org/uniprotkb/stream"

fetch() {  # fetch <query> <outfile> <description>
    banner "$3"
    run curl -fL --retry 3 --retry-delay 5 \
        "${BASE}?compressed=true&fields=${FIELDS}&format=tsv&query=($1)+AND+(reviewed:true)" \
        -o "$DEST/$2"
}

# three protein families, by InterPro domain
fetch "IPR002347" "uniprot_IPR002347.tsv.gz"   "SDRs -- short-chain dehydrogenase/reductase (IPR002347)"
fetch "IPR005225" "uniprot_IPR005225.tsv.gz"   "Small GTP-binding domain (IPR005225)"
fetch "IPR013126" "uniprot_IPR013126.tsv.gz"   "Heat shock protein 70 family (IPR013126)"

# three proteomes
fetch "UP000001584" "uniprot_UP000001584.tsv.gz" "Mycobacterium tuberculosis proteome (UP000001584)"
fetch "UP000000532" "UP000000532_reviewed.tsv.gz" "Thermus thermophilus proteome (UP000000532)"
fetch "UP000000625" "UP000000625_reviewed.tsv.gz" "Escherichia coli proteome (UP000000625)"

banner "tables written to $DEST"
echo "Copy them over data/uniprot/ to use them in place of the shipped versions."
