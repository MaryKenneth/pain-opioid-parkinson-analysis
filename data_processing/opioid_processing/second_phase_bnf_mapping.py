import pandas as pd
from thefuzz import process
from tqdm import tqdm
import time
import os

print("🎯 IN-PLACE FUZZY UPDATE FOR SORTED FILE")
print("=" * 50)

# === File paths ===
main_file = r"path/to/filtered_opioid_prescriptions_with_bnf_code.csv"
bnf_path = r"path/to/bnf_code_current_202505_version_88.csv"

print(f"📁 Working with file: {main_file}")
print(f"📚 BNF reference: {bnf_path}")

# === Safety check ===
if not os.path.exists(main_file):
    print(f"❌ ERROR: File not found!")
    exit()

print(f"\n⚠️  SAFETY REMINDER:")
print(f"   This will modify your file IN-PLACE")
print(f"   Make sure you have a backup!")
confirm = input("   Continue? (y/n): ").lower().strip()
if confirm != 'y':
    print("❌ Cancelled by user")
    exit()

# === Load data ===
print(f"\n📊 Loading data...")
start_time = time.time()

# Load the sorted file
print("   Loading main file...")
df = pd.read_csv(main_file)
total_rows = len(df)
print(f"   ✅ Loaded {total_rows:,} total rows")

# Find where "Not Found" rows end
not_found_mask = df['bnf_complete_code'] == 'Not Found'
not_found_count = not_found_mask.sum()
not_found_rows = df[not_found_mask]

print(f"   📋 Found {not_found_count:,} 'Not Found' rows to process")
print(f"   📋 Found {total_rows - not_found_count:,} already matched rows (will be left alone)")

if not_found_count == 0:
    print("   ✅ No 'Not Found' rows to process!")
    exit()

# Load BNF lookup
print("   Loading BNF reference...")
bnf_df = pd.read_csv(bnf_path)
bnf_df["BNF_PRESENTATION_clean"] = (
    bnf_df["BNF_PRESENTATION"]
    .str.lower()
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)
bnf_lookup = dict(zip(bnf_df["BNF_PRESENTATION_clean"], bnf_df["BNF_PRESENTATION_CODE"]))
print(f"   ✅ Loaded {len(bnf_lookup):,} BNF entries")

load_time = time.time() - start_time
print(f"   ⏱️  Loading completed in {load_time:.1f}s")

# === Show current score distribution ===
print(f"\n📊 CURRENT SCORE DISTRIBUTION OF 'NOT FOUND' ROWS:")
score_counts = not_found_rows['match_score'].value_counts().sort_index()
for score, count in score_counts.head(10).items():
    print(f"   Score {score}: {count:,} rows")
if len(score_counts) > 10:
    print(f"   ... and {len(score_counts) - 10} more score values")

# === Threshold selection ===
print(f"\n🎛️  THRESHOLD SELECTION:")
print(f"   Your current 'Not Found' scores: {not_found_rows['match_score'].min()}-{not_found_rows['match_score'].max()}")
print(f"   Recommended thresholds:")
print(f"   • 75+ (Aggressive): More matches, some may be questionable")
print(f"   • 80+ (Moderate): Good balance of quality and quantity")  
print(f"   • 85+ (Conservative): High quality, fewer matches")

while True:
    try:
        threshold = int(input("\n🎯 Enter threshold (70-90): "))
        if 70 <= threshold <= 90:
            break
        else:
            print("Please enter a number between 70-90")
    except ValueError:
        print("Please enter a valid number")

print(f"✅ Using threshold: {threshold}")

# === Fuzzy matching function ===
def fuzzy_match(name, lookup, threshold):
    """
    Enhanced fuzzy matching with exact match first
    """
    if pd.isna(name):
        return "Missing", 0
    
    # Clean the drug name
    clean_name = str(name).lower().strip()
    clean_name = ' '.join(clean_name.split())  # Normalize whitespace
    
    # Try exact match first (fast path)
    if clean_name in lookup:
        return lookup[clean_name], 100
    
    # Full fuzzy matching
    try:
        match, score = process.extractOne(clean_name, lookup.keys())
        if score >= threshold:
            return lookup[match], score
        return "Not Found", score
    except:
        return "Not Found", 0

# === Process in chunks ===
chunk_size = 5000  # Smaller chunks for frequent saves
not_found_indices = df[not_found_mask].index.tolist()
total_chunks = (len(not_found_indices) + chunk_size - 1) // chunk_size

print(f"\n🔄 PROCESSING {not_found_count:,} 'NOT FOUND' ROWS:")
print(f"   Chunk size: {chunk_size:,}")
print(f"   Total chunks: {total_chunks:,}")
print(f"   Will update file in-place every chunk")

# Statistics tracking
new_matches = 0
still_unmatched = 0
exact_matches = 0
fuzzy_matches = 0

start_processing = time.time()

try:
    for chunk_num in range(total_chunks):
        # Get indices for this chunk
        chunk_start_idx = chunk_num * chunk_size
        chunk_end_idx = min((chunk_num + 1) * chunk_size, len(not_found_indices))
        chunk_indices = not_found_indices[chunk_start_idx:chunk_end_idx]
        
        print(f"\n📦 Processing chunk {chunk_num + 1}/{total_chunks} ({len(chunk_indices):,} rows)")
        chunk_start_time = time.time()
        
        # Process this chunk
        chunk_new_matches = 0
        chunk_exact = 0
        chunk_fuzzy = 0
        
        # Create progress bar for this chunk
        for idx in tqdm(chunk_indices, desc=f"Chunk {chunk_num + 1}", leave=False):
            drug_name = df.at[idx, 'drug_name']
            
            # Apply fuzzy matching
            new_code, new_score = fuzzy_match(drug_name, bnf_lookup, threshold)
            
            # Update the dataframe IN-PLACE if we found a match
            if new_code != "Not Found":
                df.at[idx, 'bnf_complete_code'] = new_code
                df.at[idx, 'match_score'] = new_score
                chunk_new_matches += 1
                
                if new_score == 100:
                    chunk_exact += 1
                else:
                    chunk_fuzzy += 1
            else:
                # Update score even if still not found (to show the new attempt)
                df.at[idx, 'match_score'] = new_score
        
        # Update statistics
        new_matches += chunk_new_matches
        still_unmatched += len(chunk_indices) - chunk_new_matches
        exact_matches += chunk_exact
        fuzzy_matches += chunk_fuzzy
        
        # SAVE FILE AFTER EACH CHUNK (in-place update)
        print(f"   💾 Saving file...")
        save_start = time.time()
        df.to_csv(main_file, index=False)
        save_time = time.time() - save_start
        
        # Show chunk progress
        chunk_time = time.time() - chunk_start_time
        rows_per_sec = len(chunk_indices) / max(chunk_time - save_time, 0.1)  # Exclude save time
        
        print(f"   ✅ Chunk completed:")
        print(f"      Processing: {chunk_time - save_time:.1f}s ({rows_per_sec:.0f} rows/sec)")
        print(f"      Saving: {save_time:.1f}s")
        print(f"      New matches: {chunk_new_matches:,}/{len(chunk_indices):,} ({chunk_new_matches/len(chunk_indices)*100:.1f}%)")
        print(f"      Running total: {new_matches:,} new matches found")
        
        # ETA calculation
        elapsed_total = time.time() - start_processing
        remaining_chunks = total_chunks - (chunk_num + 1)
        if chunk_num > 0:
            avg_time_per_chunk = elapsed_total / (chunk_num + 1)
            eta_minutes = (remaining_chunks * avg_time_per_chunk) / 60
            print(f"      ETA: {eta_minutes:.0f} minutes remaining")

    # === Final Results ===
    print(f"\n🎉 PROCESSING COMPLETE!")
    
    total_time = time.time() - start_processing
    
    # Calculate final statistics
    current_matched = len(df[df['bnf_complete_code'] != 'Not Found'])
    current_unmatched = total_rows - current_matched
    overall_match_rate = current_matched / total_rows * 100
    
    print(f"\n📊 FINAL STATISTICS:")
    print(f"   Total rows in file: {total_rows:,}")
    print(f"   Rows processed: {not_found_count:,}")
    print(f"   New matches found: {new_matches:,} ({new_matches/not_found_count*100:.1f}% of processed)")
    print(f"   Still unmatched: {current_unmatched:,}")
    print(f"   Overall match rate: {overall_match_rate:.1f}%")
    print(f"   Breakdown of new matches:")
    print(f"   Exact matches: {exact_matches:,}")
    print(f"   Fuzzy matches: {fuzzy_matches:,}")
    print(f"   Total processing time: {total_time/60:.1f} minutes")
    
    print(f"\n✅ FILE UPDATED IN-PLACE: {main_file}")
    print(f"   Your file now has {new_matches:,} more matched records!")

except KeyboardInterrupt:
    print(f"\n⚠️ Processing interrupted!")
    print(f"   File has been updated with {new_matches:,} new matches so far")
    print(f"   You can resume by running the script again (it will only process remaining 'Not Found' rows)")

except Exception as e:
    print(f"\n❌ Error occurred: {e}")
    print(f"   File has been updated with {new_matches:,} new matches so far")
    print(f"   You may need to restore from backup and try again")

print(f"\n🏁 Script finished!")