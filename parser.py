import re        # Regular Expressions: lets us search for text patterns like dates and cities
import pymupdf   # PyMuPDF: reads PDF files and extracts their text

def extract_text_from_pdf(uploaded_file) -> str:
    """
    Reads an uploaded PDF in memory, extracts all lines of text, and stitches
    together lines that were split apart by PDF column formatting.
    """
    # 1. Read the raw bytes from the uploaded file and open it as a PDF document
    pdf_bytes = uploaded_file.getvalue()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")

    # 2. Loop through every page and collect every non-empty line of text
    raw_lines = [
        line.strip()
        for page in doc
        for line in page.get_text("text").splitlines()
        if line.strip()
    ]

    # 3. Define Regex patterns to recognize standalone dates, locations, and skill labels
    # Matches date ranges like "Jan 2024 – Aug 2026" or "2022 - Present"
    date_only_re = re.compile(
        r"^((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\s*[–-]\s*(?:Present|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})|\b20\d{2}\s*[–-]\s*(?:Present|20\d{2}))$",
        re.I,
    )
    # Matches global locations like "Toronto, ON", "Mumbai, India | CGPA: 7.5/10.0", or "Remote"
    loc_only_re = re.compile(
        r"^([A-Z][a-zA-Z\s.-]+,\s*[A-Z][a-zA-Z\s.-]+(?:\s*\|\s*(?:CGPA|GPA):.*)?|Remote|Hybrid)$"
    )
    # Matches skill category headers ending in a colon, like "Languages:"
    skill_label_re = re.compile(r"^[A-Z][a-zA-Z\s&/]+:$")

    # 4. Walk through the raw lines and stitch broken pairs back together
    merged_lines = []
    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        next_line = raw_lines[i + 1] if i + 1 < len(raw_lines) else ""

        # Case A: If "Languages:" is followed by "Python, SQL..." on the next line, join them
        if skill_label_re.match(line) and next_line and not skill_label_re.match(next_line):
            merged_lines.append(f"{line} {next_line}")
            i += 2  # Skip ahead by 2 since we consumed both lines
            continue

        # Case B: If a Company/University name is followed by a standalone Date, join them
        if next_line and date_only_re.match(next_line):
            merged_lines.append(f"{line} {next_line}")
            i += 2
            continue

        # Case C: If a Job Title/Degree is followed by a standalone Location/CGPA, join them
        if next_line and loc_only_re.match(next_line):
            merged_lines.append(f"{line} {next_line}")
            i += 2
            continue

        # Case D: If a bullet sentence wrapped onto a second line, append it to the previous bullet
        if (
            merged_lines
            and merged_lines[-1].startswith(("•", "-", "*"))
            and not line.startswith(("•", "-", "*"))
            and not (line.isupper() and len(line) < 45)
            and not skill_label_re.match(line)
        ):
            merged_lines[-1] = f"{merged_lines[-1]} {line}"
        else:
            # Otherwise, keep the line as its own standalone row
            merged_lines.append(line)
        i += 1

    return "\n".join(merged_lines)


def split_left_right(line: str) -> tuple[str, str]:
    """
    Takes a single clean resume line and splits it into (left_text, right_text)
    so dates, locations, and skill lists can be right-aligned in the UI and Word doc.
    """
    # Normalize any stray tabs or double spaces into single spaces
    clean = " ".join(line.replace("\t", " ").split())

    # Never split bullet points into left/right columns
    if clean.startswith(("•", "-", "*")):
        return clean, ""

    # 1. Check if the line ends with a Date Range (e.g., "Sam's Food Store Jan 2024 – Aug 2026")
    date_match = re.search(
        r"\s+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{4}\s*[–—-]\s*(?:Present|Current|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{4})|\b20\d{2}\s*[–—-]\s*(?:Present|Current|20\d{2}))$",
        clean,
        re.I,
    )
    if date_match and date_match.start() > 0:
        # Everything before the date goes left; the date itself goes right
        return clean[: date_match.start()].strip(), date_match.group(1).strip()

    # 2. Check if the line is a short Role/Degree + Location row (ignoring contact info & long sentences)
    if (
        "," in clean
        and len(clean) < 115
        and not clean.endswith(".")
        and "|" not in clean.split(",")[0]
        and "@" not in clean
        and not clean.startswith(("Languages:", "Databases", "Tools", "Methodologies:"))
    ):
        # Split at the last comma (e.g., "Data Analyst Toronto" | "ON")
        before_comma, after_comma = clean.rsplit(",", 1)
        words_before = before_comma.split()

        # Handle two-word city names like "New York" or "San Francisco" vs one-word cities like "Toronto"
        two_word_prefixes = {"New", "San", "Los", "Las", "St.", "Saint", "Port", "Fort", "Mount", "North", "South", "East", "West"}
        if len(words_before) >= 3 and words_before[-2] in two_word_prefixes:
            city = f"{words_before[-2]} {words_before[-1]}"
            left_part = " ".join(words_before[:-2])
        elif len(words_before) >= 2:
            city = words_before[-1]
            left_part = " ".join(words_before[:-1])
        else:
            city = ""
            left_part = ""

        # Return ("Data Analyst", "Toronto, ON")
        if left_part and city and "|" not in left_part:
            return left_part.strip(), f"{city}, {after_comma.strip()}"

    # 3. Check if the line is a Technical Skills row (e.g., "Languages: Python, SQL, Dart")
    skill_match = re.match(r"^([A-Z][a-zA-Z\s&/]+:)\s+(.+)$", clean)
    if skill_match:
        # Return ("Languages:", "Python, SQL, Dart")
        return skill_match.group(1).strip(), skill_match.group(2).strip()

    # Default: return the whole line on the left with nothing on the right
    return clean, ""
