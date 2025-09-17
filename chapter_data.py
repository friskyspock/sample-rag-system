from pypdf import PdfReader
import re
import os
import json

header_pattern = re.compile(r"^Harmonized Tariff Schedule of the United States Revision 14 \(2025\)\nAnnotated for Statistical Reporting Purposes", re.MULTILINE)

def get_data_from_pdf(pdf_path):
    reader = PdfReader(pdf_path)
    useful_pages = []
    for page in reader.pages:
        text = page.extract_text()
        if "................." in text:
            break
        text = header_pattern.sub("", text)
        useful_pages.append(text.strip())
    return useful_pages

if __name__ == "__main__":
    section_data = []
    chapter_data = []
    chapter_index = 0
    for i in range(1,23):
        section_name = f"Section_{i:02d}"
        print(f"Processing {section_name}")
        for j in range(len(os.listdir(f"hts_gov_docs/Section{i:02d}"))-1):
            section_text = ""
            chapter_text = ""
            chapter_index += 1
            chapter_name = f"Chapter_{chapter_index:02d}"
            pdf_path = f"hts_gov_docs/Section{i:02d}/Chapter {chapter_index}.pdf"
            if os.path.exists(pdf_path):
                print(f".... Processing {chapter_name}")
                pages = get_data_from_pdf(pdf_path)
                if j == 0:
                    break_point = 0
                    for k, text in enumerate(pages):
                        if not text.startswith("CHAPTER"):
                            section_text += text + "\n"
                            break_point = k
                            break
                    print(f"........ Breaking at page {break_point+1}")
                    for text in pages[break_point+1:]:
                        chapter_text += text + "\n"
                    section_data.append({
                        "section_name": section_name,
                        "text": section_text.strip()
                    })
                    chapter_data.append({
                        "chapter_name": chapter_name,
                        "text": chapter_text.strip()
                    })
                else:
                    for text in pages:
                        chapter_text += text + "\n"
                    chapter_data.append({
                        "chapter_name": chapter_name,
                        "text": chapter_text.strip()
                    })


    with open("hts_gov_docs/section_data.json", "w") as f:
        json.dump(section_data, f, indent=2)

    with open("hts_gov_docs/chapter_data.json", "w") as f:
        json.dump(chapter_data, f, indent=2)