import os
import pandas as pd
import re
from paperscraper.pdf import save_pdf
from Bio import Entrez
import argparse
import glob
import tqdm
tqdm.tqdm.pandas()
import requests
from xml.etree import ElementTree
import time

def create_ag_parser():
        parser = argparse.ArgumentParser(description="Program to download papers from a csv UNIPROT file")
        parser.add_argument("-c", "--csv", type=str, required=True, help="The CSV file obtained from uniprot")
        parser.add_argument("-pc","--pmid_col", type=str, default="PubMed ID", help="The column of pmids")
        parser.add_argument("-a", "--api_keys_txt", type=str, default="api_keys.txt", help="A file with the api_keys of the publishers to download the papers")
        parser.add_argument("-e","--email", type=str, required=True, help="The email to interect with ENTREZ database")
        parser.add_argument("-ea","--entrez_api_key", help="The api key to interact with the entrez database, if available")
        parser.add_argument("-j","--json_name", type=str, default="papers_metadata.json", help="The name and extension of the output json containing the metadata of the publications")
        parser.add_argument("-m","--max", type=int, default=50, help="The max number of papers to try to download")
        parser.add_argument("-o","--output", type=str, default="pdfs", help="The directory where to store the pdfs and xmls")

        return parser

def fetch_doi_from_pmid(pmid):
    """Fetch DOI using Entrez for a given PMID."""
    try:
        handle = Entrez.efetch(db="pubmed", id=pmid, retmode="xml")
        records = Entrez.read(handle)
        article = records['PubmedArticle'][0]
        article_ids = article['PubmedData']['ArticleIdList']
        for id_item in article_ids:
            if id_item.attributes.get('IdType') == 'doi':
                return str(id_item)
    except Exception as e:
        print(f"Error fetching DOI for PMID {pmid}: {e}")
    return None


def download_paperscraper(df, 
                          pmid_col="PubMed ID", 
                          api_keys_txt="api_keys.txt", 
                          output_dir="pubmed_pdf_downloads", 
                          max_papers=10, 
                          batch_size=10, 
                          delay_secs=5):

    os.makedirs(output_dir, exist_ok=True)

    # Step 1: Extract unique PMIDs
    pmid_series = df[pmid_col].dropna().astype(str)
    all_pmids = set()
    for entry in pmid_series:
        all_pmids.update(re.findall(r'\d+', entry))

    # Step 2: Filter out already downloaded PDFs
    pmids_to_download = []
    for pmid in all_pmids:
        pdf_path = os.path.abspath(os.path.join(output_dir, f"{pmid}.pdf"))
        xml_path = os.path.abspath(os.path.join(output_dir, f"{pmid}.xml"))
        print(pdf_path, xml_path)
        if (not os.path.isfile(pdf_path)) or (not os.path.isfile(xml_path)):
            pmids_to_download.append(pmid)
            if len(pmids_to_download) >= max_papers:
                break  # Enforce max_papers early

    if not pmids_to_download:
        print("All PDFs already downloaded.")
        return

    # Step 3: Download papers
    for pmid in tqdm.tqdm(pmids_to_download, desc="Downloading papers"):
        doi = fetch_doi_from_pmid(pmid)
        if not doi:
            print(f"DOI not found for PMID {pmid}, skipping.")
            continue
        save_pdf({'doi': doi},
                 filepath=os.path.join(output_dir, f"{pmid}.pdf"),
                 api_keys=api_keys_txt)
        time.sleep(delay_secs)  # Be nice to API

def check_downloaded(output_dir):
    output_dir = os.path.abspath(output_dir)
    files_pdfs = glob.glob(os.path.join(output_dir, "*"))
    paper_metadata = {"PMID": [], "Format": [], "Path":[]}
    for file in files_pdfs:
        basename = os.path.basename(file)
        name, ext = os.path.splitext(basename)
        paper_metadata["Path"].append(file)
        paper_metadata["PMID"].append(name)
        paper_metadata["Format"].append(ext.lstrip('.'))
    paper_metadata = pd.DataFrame(paper_metadata)
    return paper_metadata

def fetch_data(row):
    """ Auxiliary function to gather data from a dataframe"""
    pmid = row["PMID"]
    fetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    fetch_params = {'db': 'pubmed','id': pmid,'retmode': 'xml'}
    fetch_response = requests.get(fetch_url, params=fetch_params)
    title = pub_date = source = url = None
    if fetch_response.status_code == 200:
        try:
            fetch_root = ElementTree.fromstring(fetch_response.content)
        except ElementTree.ParseError as e:
            print(f"Error parsing XML for PMCID {pmcid}: {e}")
        docsum = fetch_root.find(".//DocSum")
        if docsum is not None:
            title = docsum.findtext('.//Item[@Name="Title"]')
            authors = [item.text for item in docsum.findall('.//Item[@Name="Author"]')]
            pub_date = docsum.findtext('.//Item[@Name="PubDate"]')
            source = docsum.findtext('.//Item[@Name="Source"]')
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    time.sleep(1)
    print(f"Info of {pmid} collected")
    return pd.Series([title, pub_date, source, url])

def remove_empty_xmls(output_dir):
    removed = 0
    xml_paths = glob.glob(os.path.join(output_dir, "*.xml"))
    for path in xml_paths:
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            if "[Error] : No result can be found." in content:
                os.remove(path)
                removed += 1
        except Exception as e:
                print(f"Could not process {os.path.basename(path)}: {e}")
    return removed



if __name__ == "__main__":
        parser = create_ag_parser()
        args = parser.parse_args()
        Entrez.email = args.email
        fetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
        if args.entrez_api_key:
            Entrez.api_key = args.entrez_api_key
        df = pd.read_csv(args.csv, sep="\t", compression="infer")
        download_paperscraper(df, args.pmid_col, args.api_keys_txt, args.output, args.max)
        removed_count = remove_empty_xmls(args.output)
        print(f"Removed {removed_count} empty XML file(s).")
        df_metadata = check_downloaded(args.output)
        df_metadata[["title", "pub_date", "source", "url"]] = df_metadata.progress_apply(fetch_data, axis=1)
        df_metadata.set_index("PMID").to_json(args.json_name, orient="index", indent=2)

