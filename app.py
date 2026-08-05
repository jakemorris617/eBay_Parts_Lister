import os
import re
import json
import requests
import os
import statistics
import base64
from dotenv import load_dotenv
from google import genai
from google.genai import types
from flask import Flask, render_template, request
from PIL import Image

app = Flask(__name__)
load_dotenv()
client = genai.Client()

def validate_porsche_part_number(part_num):
    pattern = r"^\d{3}\.\d{3}\.\d{3}\.\d{2}$"
    if re.match(pattern, part_num):
        return True
    return False

def get_fresh_ebay_token():
    client_id = os.environ.get("EBAY_CLIENT_ID")
    client_secret = os.environ.get("EBAY_CLIENT_SECRET")
    refresh_token = os.environ.get("EBAY_REFRESH_TOKEN")

    if not client_id or not refresh_token:
        print("Error: Missing eBay credentials in the .env file.")
        return None

    credentials = f"{client_id}:{client_secret}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    url = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {encoded_credentials}"
    }

    payload = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token
    }

    try:
        response = requests.post(url, headers=headers, data=payload)
        response.raise_for_status()
        data = response.json()
        print("Successfully generated a fresh background eBay Access Token!")
        return data["access_token"]
    except requests.exceptions.RequestException as e:
        print(f"Failed to auto-refresh eBay token: {e}")
        return None
    
def get_fitment_data(part_num):
    print(f"Connecting to eBay Sandbox Catalog for {part_num}...")
    
    ebay_token = get_fresh_ebay_token()
    if not ebay_token:
        print("Notice: Could not generate eBay Token. Using placeholder data.")
        return None

    url = f"https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search?q={part_num}&category_ids=6030"
    
    headers = {
        "Authorization": f"Bearer {ebay_token}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        "Content-Type": "application/json"
    }

    try:
        response = requests.get(url, headers=headers)
        
        response.raise_for_status() 
        
        data = response.json()
        
        if "itemSummaries" in data and len(data["itemSummaries"]) > 0:
            
            best_match = data["itemSummaries"][0]
            
            epid = best_match.get("epid", "No ePID found")
            raw_title = best_match.get("title", "Unknown Porsche Part")
            
            clean_name = raw_title.replace(part_num, "").strip()
            
            print(f"Success! Found ePID: {epid}")
            
            return {
                "part_name": clean_name,
                "brand": "Porsche",
                "epid": epid,
                "fitment_range": "Fitment managed by eBay ePID" 
            }
        else:
            print(f"No catalog matches found on eBay for part number: {part_num}.")
            return {
                "part_name": "Unknown Part",
                "brand": "Porsche",
                "epid": None,
                "fitment_range": "Unknown"
            }

    except requests.exceptions.RequestException as e:
        print(f"eBay API Connection Error: {e}")
        return None

def compress_and_resize_image(uploaded_file, output_path, max_size=(1600, 1600), quality=85):

    try:
        img = Image.open(uploaded_file)
        
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
            
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        img.save(output_path, format="JPEG", quality=quality, optimize=True)
        
        new_size_kb = os.path.getsize(output_path) / 1024
        print(f"Image successfully compressed to {new_size_kb:.1f} KB")
        return True
        
    except Exception as e:
        print(f"Error during image compression: {e}")
        return False
    
def analyze_part_condition(image_paths, part_name):

    print(f"Uploading {len(image_paths)} photos and analyzing condition of {part_name}...")
    
    try:
        uploaded_images = []
        for path in image_paths:
            uploaded_images.append(client.files.upload(file=path))

        prompt = f"""
        Act as an expert Porsche mechanic. Examine these photos of a {part_name}.
        Identify any scratches, dents, rust, broken mounting tabs, or wear.
        You must respond STRICTLY in JSON format with exactly these keys:
        - "condition_summary" (a short 2-sentence summary of the part's state based on all photos)
        - "defects" (a list of specific issues found, or ["None visible"] if pristine)
        - "condition_score" (an integer from 1 to 10, where 10 is flawless OEM new)
        """

        contents_payload = [prompt] + uploaded_images

        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=contents_payload,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            )
        )

        condition_data = json.loads(response.text)
        print(f"AI Assessment Complete: Score {condition_data['condition_score']}/10")
        print(f"Defects Found: {', '.join(condition_data['defects'])}")
        
        return condition_data
        
    except Exception as e:
        print(f"Error during AI vision analysis: {e}")
        return {
            "condition_summary": "Error analyzing images.",
            "defects": ["Unknown"],
            "condition_score": 5
        }

def get_market_data(part_num):
    print(f"Scraping active market data for {part_num}...")
    
    ebay_token = get_fresh_ebay_token()
    if not ebay_token:
        print("Notice: Could not generate eBay Token. Using placeholder data.")
        return {"median": 100.00, "min": 100.00, "max": 100.00, "sample_size": 0}

    url = f"https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search?q={part_num}&category_ids=6030&limit=30"
    
    headers = {
        "Authorization": f"Bearer {ebay_token}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        "Content-Type": "application/json"
    }

    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        prices = []
        if "itemSummaries" in data:
            for item in data["itemSummaries"]:
                if "price" in item and "value" in item["price"]:
                    try:
                        prices.append(float(item["price"]["value"]))
                    except ValueError:
                        continue
        
        if len(prices) < 3:
            print(f"Not enough market data for {part_num}. Defaulting to baseline.")
            return {"median": 100.00, "min": 100.00, "max": 100.00, "sample_size": len(prices)}
            

        median_price = statistics.median(prices)
        min_price = min(prices)
        max_price = max(prices)
        
        print(f"Market stats: {len(prices)} items | Range: ${min_price:.2f} - ${max_price:.2f} | Median: ${median_price:.2f}")
        
        return {
            "median": round(median_price, 2),
            "min": round(min_price, 2),
            "max": round(max_price, 2),
            "sample_size": len(prices)
        }

    except requests.exceptions.RequestException as e:
        print(f"eBay Pricing API Connection Error: {e}")
        return {"median": 100.00, "min": 100.00, "max": 100.00, "sample_size": 0}

def ai_pricing_strategy(part_name, condition_data, market_data):
    print("Consulting AI pricing strategist...")
    
    prompt = f"""
    You are an expert pricing strategist for a high-end Porsche parts eBay store. 
    Calculate a highly competitive but profitable final listing price for this {part_name}.
    
    Market Data (Active Listings):
    - Sample Size: {market_data['sample_size']} competing items
    - Lowest Price: ${market_data['min']}
    - Median Price: ${market_data['median']}
    - Highest Price: ${market_data['max']}
    
    Physical Condition of our part:
    - AI Condition Score (1-10): {condition_data['condition_score']}
    - Known Defects: {', '.join(condition_data['defects'])}
    
    Logic: If our condition score is high (9-10), price it closer to the median or max. If the part has serious defects, price it closer to the minimum to ensure it sells.
    
    Respond STRICTLY in JSON format with exactly these keys:
    - "recommended_price" (a float representing the exact dollar amount)
    - "pricing_rationale" (a 1-sentence explanation of why you chose this price based on the defects and market data)
    """

    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )
        
        strategy = json.loads(response.text)
        print(f"AI Recommended Price: ${strategy['recommended_price']} ({strategy['pricing_rationale']})")
        return strategy
        
    except Exception as e:
        print(f"Error generating AI pricing strategy: {e}")
        return {"recommended_price": market_data['median'], "pricing_rationale": "Fallback to median market price."}
    
def generate_listing_content(part_num, fitment, condition):
    print("Drafting professional eBay title and HTML description via AI...")

    prompt = f"""
    You are an expert copywriter for a high-end independent Porsche parts eBay store.
    I am giving you the raw data for an OEM Porsche part. I need you to write a highly converting, SEO-optimized eBay listing.

    Raw Data:
    - Part Number: {part_num}
    - Part Name: {fitment['part_name']}
    - Fitment: {fitment['fitment_range']}
    - Condition Summary: {condition['condition_summary']}
    - Known Defects: {', '.join(condition['defects'])}

    Task:
    Respond STRICTLY in JSON format with exactly these two keys:
    - "title": A strict eBay Motors title (Max 80 characters). Formula: [Year Range] [Make] [Model] [Part Name] OEM [Part Number].
    - "html_description": A clean, professional HTML description. Use <h2> for headers, <ul> for lists of specs/defects, and <p> for paragraphs. Do NOT include <html>, <head>, or <body> tags, just the inner HTML payload ready for eBay.
    """

    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            )
        )
        
        listing_data = json.loads(response.text)
        
        print("Success! SEO Title and HTML Description generated.")
        return listing_data
        
    except Exception as e:
        print(f"Error generating premium content: {e}")
        
        fallback_title = f"{fitment['fitment_range']} {fitment['part_name']} OEM {part_num}"
        fallback_desc = f"<p>Authentic Porsche {fitment['part_name']}. Part Number: {part_num}. Condition: {condition['condition_summary']}.</p>"
        
        return {"title": fallback_title[:80], "html_description": fallback_desc}
    
def create_ebay_draft(assets, price, fitment, image_paths):
    """
    TODO: Push data to eBay's Inventory API, map Item Specifics, upload to Picture Services.
    """
    print("\n--- Final Listing Ready for eBay ---")
    print(f"Description HTML: {assets['html_description']}")
    print(f"Calculated Price: ${price}")
    print("Status: Awaiting eBay API credentials to push draft.")

@app.route('/', methods=['GET'])
def home():
    return render_template('index.html')

@app.route('/generate', methods=['POST'])
def generate():
    part_num = request.form.get('part_num')
    uploaded_files = request.files.getlist('photos')

    if not validate_porsche_part_number(part_num):
        return "Error: Invalid part number format. Please go back and use XXX.XXX.XXX.XX format."

    image_paths = []
    for i, photo_file in enumerate(uploaded_files):
        if photo_file and photo_file.filename != '':
            temp_path = f"temp_image_{i}.jpg"
            print(f"Processing and compressing photo {i+1}...")
            compress_and_resize_image(photo_file, temp_path)
            image_paths.append(temp_path)

    clean_search_num = part_num.replace(".", "").replace("-", "")

    fitment = get_fitment_data(clean_search_num)
    if not fitment:
        fitment = {
            "part_name": "Porsche Part",
            "brand": "Porsche",
            "epid": None,
            "fitment_range": "Porsche OEM Fitment"
        }
    
    if len(image_paths) > 0:
        condition = analyze_part_condition(image_paths, fitment["part_name"])
        for path in image_paths:
            os.remove(path)
    else:
        condition = {"condition_score": 10, "condition_summary": "Assumed New/Perfect", "defects": ["None"]}

    market_data = get_market_data(clean_search_num)
    
    pricing_strategy = ai_pricing_strategy(fitment["part_name"], condition, market_data)
    price = pricing_strategy["recommended_price"]
    
    listing_assets = generate_listing_content(part_num, fitment, condition)

    return render_template('index.html', 
                           title=listing_assets['title'], 
                           price=price, 
                           html_desc=listing_assets['html_description'])

if __name__ == "__main__":
    print("Starting Porsche Parts Web Server...")
    print("Open your web browser and go to: http://127.0.0.1:5000")
    app.run(debug=True)