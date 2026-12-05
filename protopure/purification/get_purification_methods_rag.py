# --- repo-relative imports -------------------------------------------------
# These modules are run as scripts (python protopure/<stage>/<name>.py), not as
# an installed package, so the sibling stage directories are not on sys.path.
# Added here rather than rewriting every import to protopure.<stage>.<name>,
# which would break running a script from inside its own directory.
import os as _os, sys as _sys
_PKG = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _os.path.basename(_PKG) != "protopure":            # e.g. analysis/benchmark/
    _PKG = _os.path.join(_os.path.dirname(_PKG), "protopure")
for _d in ("prompts", "common", "retrieve"):
    _p = _os.path.join(_PKG, _d)
    if _os.path.isdir(_p) and _p not in _sys.path:
        _sys.path.insert(0, _p)
# ---------------------------------------------------------------------------

import sys
sys.path.append("../prompts_class")
from extractor import InformationProteins
from prompt import run_prompt, PROMPT
import argparse
from langchain_core.documents import Document
import os
import json
from langchain.text_splitter import RecursiveCharacterTextSplitter
#from langchain_community.vectorstores import Chroma
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_core.utils.function_calling import convert_to_openai_function
from langchain_openai import ChatOpenAI
import tqdm
from langchain_core.runnables import RunnableParallel, RunnablePassthrough
from langchain.output_parsers.openai_functions import JsonOutputFunctionsParser

def create_ag_parser():
        parser = argparse.ArgumentParser(description="Program to get the purifications method from a json file")
        parser.add_argument("-j", "--json", type=str, required=True, help="The JSON with the material methods")
        parser.add_argument("-m","--model", type=str, required=True, help="The name of chatgpt model")
        parser.add_argument("-jn", "--json_name", type=str, default="Materials and Methods", help="The name of the key with the materials and methodos in the JSON")
        parser.add_argument("-v", "--vector_store", type=str,required=True, help="The path of the vectorstore (to create or to read)")
        parser.add_argument("-cs", "--chunk_size", type=int, default=600, help="The chunk size for the vectorstore")
        parser.add_argument("-co", "--chunk_overlap", type=int, default=100, help="The chunk overlap for the vectorstore")
        parser.add_argument("-o","--output", type=str, required=True, help="The path and name of the JSON output")

        return parser

def load_data(json_, json_name):
    with open(json_, "r") as f:
        raw_data = json.load(f)

    docs = []

    for paper_id, entry in raw_data.items():
        if json_name in entry:
            content = entry[json_name]
            metadata = {
                "source": paper_id,
                "title": entry.get("title", ""),
                "abstract": entry.get("abstract", "")
            }
            docs.append(Document(page_content=content, metadata=metadata))
    
    return docs


def make_vectorstore(docs, chunk_size, chunk_overlap, vector_store_path):
    if os.path.exists(vector_store_path):
        print("Loading existing vector store...")
        vectordb = Chroma(
            persist_directory=vector_store_path,
            embedding_function=OpenAIEmbeddings()
        )
    else:
        print("Creating new vector store...")
        text_s = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )
        splits = text_s.split_documents(docs)
        vectordb = Chroma.from_documents(
            documents=splits,
            embedding=OpenAIEmbeddings(),
            persist_directory=vector_store_path
        )
    return vectordb

def load_model_with_function(model_name):
    tools = [InformationProteins]
    functions = [convert_to_openai_function(tool) for tool in tools]
    model = ChatOpenAI(model_name=model_name, temperature=0.0)
    model_with_forced_function = model.bind_functions(tools)
    return model_with_forced_function

def get_purification_methods(model_, vectordb):
    answers = {}  # keys will be file names
    origin = vectordb._collection.get(include=['metadatas'])

    files_ = [origin["metadatas"][i]["source"] for i in range(len(origin["metadatas"]))]
    files = list(set(files_))

    for file in tqdm.tqdm(files):
        filter_dict = {'source': {"$eq": file}}
        base_retriever = vectordb.as_retriever(
            search_type="mmr",
            search_kwargs={'k': 15, 'filter': filter_dict}
        )

        rag_chain = (
            RunnableParallel({"context": base_retriever, "question": RunnablePassthrough()})
            | PROMPT
            | model_
            | JsonOutputFunctionsParser()
        )

        try:
            answer = rag_chain.invoke(run_prompt)

            # Normalize and extract proteins
            proteins = answer.get('proteins', [])

            # Store result
            answers[file] = {
                "proteins": proteins
            }

        except Exception as e:
            answers[file] = {
                "error": str(e),
                "proteins": []
            }

    return answers

if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()
    docs = load_data(args.json, args.json_name)
    vectordb = make_vectorstore(docs, args.chunk_size, args.chunk_overlap, args.vector_store)
    model = load_model_with_function(args.model)
    results = get_purification_methods(model, vectordb)
    with open(args.output, "w") as f:
        json.dump(results, f, indent=2)
