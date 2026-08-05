import requests
import base64
import urllib.parse

# --- 1. Fill these 4 variables in! ---
CLIENT_ID ="European-EPEtest1-SBX-8a4b427e1-02aaadbf"
CLIENT_SECRET = "SBX-a4b427e1cef1-a868-4dec-bc2b-50f3"
RU_NAME = "European_Perfor-European-EPEtes-gbkxvhc"
AUTH_CODE = "v%5E1.1%23i%5E1%23p%5E3%23f%5E0%23r%5E1%23I%5E3%23t%5EUl41Xzg6NTg5QkFENTZDOTRCQzA0QjcyRDU0MjVCMUU5MjVBQjVfMV8xI0VeMTI4NA%3D%3D"

# --- 2. Decode the URL and Encode the Credentials ---
# This ensures any weird characters from the URL bar are handled correctly
clean_auth_code = urllib.parse.unquote(AUTH_CODE)

credentials = f"{CLIENT_ID}:{CLIENT_SECRET}"
encoded_credentials = base64.b64encode(credentials.encode()).decode()

# --- 3. Request the Tokens ---
url = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"

headers = {
    "Content-Type": "application/x-www-form-urlencoded",
    "Authorization": f"Basic {encoded_credentials}"
}

payload = {
    "grant_type": "authorization_code",
    "code": clean_auth_code,
    "redirect_uri": RU_NAME
}

# --- 4. Execute and Print ---
try:
    response = requests.post(url, headers=headers, data=payload)
    data = response.json()
    
    if "refresh_token" in data:
        print("\nSUCCESS! Paste this into your .env file as EBAY_REFRESH_TOKEN:\n")
        print(data["refresh_token"])
        print("\n")
    else:
        print("\nError generating token:", data)
except Exception as e:
    print("Request failed:", e)