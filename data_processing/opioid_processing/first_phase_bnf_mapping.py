import pandas as pd
from thefuzz import fuzz
import time
import os

print("🚀 SIMPLE FAST BNF MATCHING")
print("=" * 40)

# === File paths ===
scripts_path = r"path/to/filtered_opioid_prescriptions.csv"
bnf_path = r"path/to/bnf_code_current_202505_version_88.csv"
output_path = r"path/to/filtered_opioid_prescriptions_with_bnf_code.csv"

# === Check for existing output ===
if os.path.exists(output_path):
    existing_df = pd.read_csv(output_path)
    print(f"⚠️  EXISTING OUTPUT FOUND: {len(existing_df):,} rows")
    response = input("Continue from where it left off? (y/n): ").lower()
    if response == 'y':
        # Find where to resume
        start_row = len(existing_df)
        print(f"📍 Resuming from row {start_row:,}")
    else:
        backup_path = output_path.replace('.csv', f'_backup_{int(time.time())}.csv')
        existing_df.to_csv(backup_path, index=False)
        print(f"💾 Existing file backed up to: {backup_path}")
        start_row = 0
else:
    start_row = 0
    print("🆕 Starting fresh - no existing output found")

# === Load BNF lookup ===
print("Loading BNF reference...")
start = time.time()
bnf_df = pd.read_csv(bnf_path)
bnf_df["clean_name"] = bnf_df["BNF_PRESENTATION"].str.lower().str.strip()
bnf_lookup = dict(zip(bnf_df["clean_name"], bnf_df["BNF_PRESENTATION_CODE"]))
print(f"✅ BNF loaded: {len(bnf_lookup):,} entries in {time.time()-start:.1f}s")

# === Simple matching function ===
def simple_match(drug_name, threshold=85):
    if pd.isna(drug_name):
        return "Missing", 0
    
    clean_drug = str(drug_name).lower().strip()
    
    # Exact match first
    if clean_drug in bnf_lookup:
        return bnf_lookup[clean_drug], 100
    
    # Simple fuzzy match - only check first 1000 entries for speed
    best_match = None
    best_score = 0
    
    for bnf_drug in list(bnf_lookup.keys())[:1000]:  # Limit for speed
        try:
            score = fuzz.ratio(clean_drug, bnf_drug)
            if score > best_score:
                best_score = score
                best_match = bnf_drug
                
            # Early exit for very good matches
            if score >= 95:
                break
                
        except KeyboardInterrupt:
            print("\n⚠️ Interrupted!")
            return "Interrupted", 0
    
    if best_score >= threshold:
        return bnf_lookup[best_match], best_score
    else:
        return "Not Found", best_score

# === Process in small chunks ===
print("Starting processing...")
chunk_size = 10000  # Smaller chunks for responsiveness

try:
    processed = 0
    all_results = []
    
    for chunk_num, chunk in enumerate(pd.read_csv(scripts_path, chunksize=chunk_size)):
        print(f"\n📦 Processing chunk {chunk_num+1} ({len(chunk):,} rows)...")
        chunk_start = time.time()
        
        results = []
        for i, drug in enumerate(chunk["drug_name"]):
            if i % 1000 == 0:  # Progress every 1000 rows
                print(f"   {i:,}/{len(chunk):,} ({i/len(chunk)*100:.1f}%)")
            
            try:
                code, score = simple_match(drug)
                results.append((code, score))
            except KeyboardInterrupt:
                print(f"\n⚠️ Interrupted at row {i}")
                # Save what we have so far
                partial_chunk = chunk.iloc[:len(results)].copy()
                partial_chunk["bnf_complete_code"], partial_chunk["match_score"] = zip(*results)
                all_results.append(partial_chunk)
                break
        
        # Add results to chunk
        if len(results) == len(chunk):
            chunk["bnf_complete_code"], chunk["match_score"] = zip(*results)
            all_results.append(chunk)
            
            processed += len(chunk)
            chunk_time = time.time() - chunk_start
            speed = len(chunk) / chunk_time
            
            print(f"   ✅ Chunk completed in {chunk_time:.1f}s ({speed:.0f} rows/sec)")
            print(f"   📊 Total processed: {processed:,}")
            
            # Save progress every chunk
            if chunk_num == 0:
                chunk.to_csv(output_path, index=False)
            else:
                chunk.to_csv(output_path, mode='a', header=False, index=False)
        else:
            break  # Interrupted
    
    print(f"\n✅ Processing complete! Output saved to:")
    print(f"   {output_path}")
    
except KeyboardInterrupt:
    print(f"\n⚠️ INTERRUPTED! Saving partial results...")
    if all_results:
        final_df = pd.concat(all_results, ignore_index=True)
        final_df.to_csv(output_path, index=False)
        print(f"   💾 Saved {len(final_df):,} processed rows to {output_path}")
    else:
        print("   No results to save")

except Exception as e:
    print(f"\n❌ Error: {e}")