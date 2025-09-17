#!/usr/bin/env python3
"""
HTS Data MongoDB Upload Script
Transforms and uploads HTS (Harmonized Tariff Schedule) data to MongoDB
with optimized hierarchical structure for efficient querying.
"""

import csv
import json
import re, os
from datetime import datetime
from typing import Dict, List, Optional, Any
from pymongo import MongoClient, ASCENDING, TEXT, UpdateOne
from pymongo.errors import BulkWriteError
import logging
import certifi
import pandas
from dotenv import load_dotenv
load_dotenv("../.env")

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class HTSDataTransformer:
    """Transforms HTS CSV data into MongoDB-optimized documents"""
    
    def __init__(self):
        self.hts_hierarchy = {}  # Store parent-child relationships
        self.documents = []
        
    def parse_duty_rate(self, rate_string: Optional[str]) -> Optional[Dict[str, Any]]:
        """Parse duty rate string into structured format"""
        if not rate_string or rate_string.strip() == '':
            return None
            
        rate = {
            'rate': rate_string.strip(),
            'rateType': None,
            'parsedValue': None,
            'unit': None
        }
        
        rate_lower = rate_string.lower().strip()
        
        if rate_lower == 'free':
            rate['rateType'] = 'free'
            rate['parsedValue'] = 0
        elif '%' in rate_string:
            # Percentage rate
            rate['rateType'] = 'percentage'
            # Extract numeric value
            match = re.search(r'(\d+\.?\d*)\s*%', rate_string)
            if match:
                rate['parsedValue'] = float(match.group(1))
        elif '¢/kg' in rate_string:
            # Specific rate in cents per kg
            rate['rateType'] = 'specific'
            match = re.search(r'(\d+\.?\d*)\s*¢/kg', rate_string)
            if match:
                rate['parsedValue'] = float(match.group(1))
                rate['unit'] = 'cents_per_kg'
        elif '$/kg' in rate_string:
            # Specific rate in dollars per kg
            rate['rateType'] = 'specific'
            match = re.search(r'(\d+\.?\d*)\s*\$/kg', rate_string)
            if match:
                rate['parsedValue'] = float(match.group(1)) * 100  # Convert to cents
                rate['unit'] = 'cents_per_kg'
        elif '$/' in rate_string:
            # Other specific rates in dollars
            rate['rateType'] = 'specific'
            match = re.search(r'(\d+\.?\d*)\s*\$/', rate_string)
            if match:
                rate['parsedValue'] = float(match.group(1))
                rate['unit'] = 'dollars_per_unit'
        else:
            # Compound or other complex rates
            rate['rateType'] = 'compound'
            
        return rate
    
    def parse_special_duty_rate(self, rate_string: Optional[str]) -> Optional[Dict[str, Any]]:
        """Parse special duty rate with country codes"""
        if not rate_string:
            return None
            
        rate = self.parse_duty_rate(rate_string)
        if not rate:
            return None
            
        # Extract country codes
        country_match = re.search(r'\(([^)]+)\)', rate_string)
        if country_match:
            countries_str = country_match.group(1)
            rate['countries'] = [c.strip() for c in countries_str.split(',')]
            
            # Parse the rate without country codes
            rate_without_countries = rate_string[:country_match.start()].strip()
            if rate_without_countries.lower() == 'free':
                rate['rateType'] = 'free'
                rate['parsedValue'] = 0
                
        return rate
    
    def parse_unit_of_quantity(self, unit_string: Optional[str]) -> Optional[List[str]]:
        """Parse unit of quantity from JSON string or plain text"""
        if not unit_string:
            return None
            
        try:
            # Try parsing as JSON array
            return json.loads(unit_string)
        except (json.JSONDecodeError, TypeError):
            # Return as single-item list
            return [unit_string.strip()]
    
    def build_path(self, hts_number: str) -> List[str]:
        """Build hierarchical path from HTS number"""
        if not hts_number:
            return []
            
        path = []
        hts_clean = hts_number.replace('.', '')
        
        # Chapter (first 2 digits)
        if len(hts_clean) >= 2:
            path.append(hts_clean[:2])
            
        # Heading (first 4 digits)
        if len(hts_clean) >= 4:
            path.append(hts_clean[:4])
            
        # Subheading (first 6 digits)
        if len(hts_clean) >= 6:
            path.append(f"{hts_clean[:4]}.{hts_clean[4:6]}")
            
        # Full HTS number
        if hts_number not in path:
            path.append(hts_number)
            
        return path
    
    def find_parent_hts(self, hts_number: str, indent: int, 
                       processed_rows: List[Dict]) -> Optional[str]:
        """Find parent HTS number based on indent level"""
        if not hts_number or indent == 0:
            return None
            
        # Look backwards for the first item with lower indent
        for i in range(len(processed_rows) - 1, -1, -1):
            row = processed_rows[i]
            if row['indent'] < indent and row.get('htsNumber'):
                return row['htsNumber']
                
        return None
    
    def transform_row(self, csv_row: Dict[str, Any], 
                     row_index: int, all_rows: List[Dict]) -> Dict[str, Any]:
        """Transform a single CSV row into MongoDB document format"""
        # print(csv_row)
        
        # Basic fields
        doc = {
            'htsNumber': csv_row['HTS Number'] if csv_row['HTS Number'] else None,
            'indent': int(csv_row['Indent']) if csv_row['Indent'] is not None else 0,
            'description': csv_row['Description'].strip() if csv_row['Description'] else '',
            'unitOfQuantity': self.parse_unit_of_quantity(csv_row['Unit of Quantity']),
            'quotaQuantity': csv_row['Quota Quantity'],
            'additionalDuties': csv_row['Additional Duties']
        }
        
        # Parse HTS number components
        if doc['htsNumber'] and isinstance(doc['htsNumber'], str):
            doc['path'] = self.build_path(doc['htsNumber'])
            
            # Extract chapter, heading, subheading
            hts_clean = doc['htsNumber'].replace('.', '')
            doc['chapter'] = hts_clean[:2] if len(hts_clean) >= 2 else None
            doc['heading'] = hts_clean[:4] if len(hts_clean) >= 4 else None
            
            if '.' in doc['htsNumber']:
                parts = doc['htsNumber'].split('.')
                if len(parts) >= 2:
                    doc['subheading'] = f"{parts[0]}.{parts[1]}"
                else:
                    doc['subheading'] = doc['htsNumber']
            else:
                doc['subheading'] = None
                
            # Find parent
            processed_rows = self.documents[:row_index]
            doc['parentHts'] = self.find_parent_hts(
                doc['htsNumber'], doc['indent'], processed_rows
            )
        else:
            doc['path'] = []
            doc['chapter'] = None
            doc['heading'] = None
            doc['subheading'] = None
            doc['parentHts'] = None
        
        # Parse duty rates
        general_rate = self.parse_duty_rate(csv_row['General Rate of Duty'])
        special_rate = self.parse_special_duty_rate(csv_row['Special Rate of Duty'])
        column2_rate = self.parse_duty_rate(csv_row['Column 2 Rate of Duty'])
        
        doc['dutyRates'] = {
            'general': general_rate,
            'special': special_rate,
            'column2': column2_rate
        }
        
        # Set flags
        doc['hasRates'] = bool(general_rate or special_rate or column2_rate)
        doc['isLeaf'] = True  # Will be updated in post-processing
        
        # Create search text
        search_parts = []
        if doc['htsNumber']:
            search_parts.append(str(doc['htsNumber']))
        if doc['description']:
            search_parts.append(doc['description'])
        doc['searchText'] = ' '.join(search_parts)
        
        # Timestamps
        doc['createdAt'] = datetime.utcnow()
        doc['updatedAt'] = datetime.utcnow()
        
        # Initialize empty arrays for relationships
        doc['children'] = []
        doc['ancestors'] = []
        
        return doc
    
    def build_hierarchy_relationships(self):
        """Build parent-child relationships and ancestor chains"""
        logger.info("Building hierarchy relationships...")
        
        # Create HTS number to document mapping
        hts_map = {}
        for doc in self.documents:
            if doc['htsNumber']:
                hts_map[doc['htsNumber']] = doc
        
        # Build children arrays and mark non-leaf nodes
        for doc in self.documents:
            if doc['parentHts'] and doc['parentHts'] in hts_map:
                parent = hts_map[doc['parentHts']]
                if doc['htsNumber']:
                    parent['children'].append(doc['htsNumber'])
                    parent['isLeaf'] = False
        
        # Build ancestor arrays
        for doc in self.documents:
            if doc['htsNumber']:
                ancestors = []
                current_hts = doc['parentHts']
                
                while current_hts and current_hts in hts_map:
                    ancestor = hts_map[current_hts]
                    ancestors.append({
                        'htsNumber': ancestor['htsNumber'],
                        'description': ancestor['description'],
                        'indent': ancestor['indent']
                    })
                    current_hts = ancestor['parentHts']
                
                # Reverse to have root first
                doc['ancestors'] = list(reversed(ancestors))
        
        logger.info(f"Hierarchy relationships built for {len(self.documents)} documents")
    
    def transform_csv_file(self, csv_path: str) -> List[Dict[str, Any]]:
        """Transform entire CSV file into MongoDB documents"""
        logger.info(f"Reading CSV file: {csv_path}")
        
        df = pandas.read_csv(csv_path)
        df.fillna("", inplace=True)
        all_rows = df.to_dict('records')
        # with open(csv_path, 'r', encoding='utf-8') as file:
        #     reader = csv.DictReader(file)
        #     all_rows = list(reader)
            
        logger.info(f"Processing {len(all_rows)} rows...")
        
        for index, row in enumerate(all_rows):
            if index % 100 == 0:
                logger.info(f"Processed {index}/{len(all_rows)} rows")
                
            doc = self.transform_row(row, index, all_rows)
            self.documents.append(doc)
        
        # Build relationships after all documents are processed
        self.build_hierarchy_relationships()
        
        logger.info(f"Transformation complete. {len(self.documents)} documents ready")
        return self.documents


class HTSMongoDBUploader:
    """Handles MongoDB connection and data upload"""
    
    def __init__(self, connection_string: str, database_name: str, collection_name: str):
        # self.client = MongoClient(connection_string)
        self.client: MongoClient = MongoClient(connection_string, ssl=True, tlsCAFile=certifi.where())
        self.db = self.client[database_name]
        self.collection = self.db[collection_name]
        
    def create_indexes(self):
        """Create indexes for optimal querying"""
        logger.info("Creating indexes...")
        
        indexes = [
            # Primary lookup
            ('htsNumber', ASCENDING),
            
            # Hierarchical queries
            ('path', ASCENDING),
            ('parentHts', ASCENDING),
            ('ancestors.htsNumber', ASCENDING),
            
            # Classification queries
            ('chapter', ASCENDING),
            ('heading', ASCENDING),
            ('indent', ASCENDING),
            
            # Duty rate queries
            ('dutyRates.general.rateType', ASCENDING),
            ('dutyRates.special.countries', ASCENDING),
            ('hasRates', ASCENDING),
            
            # Compound indexes
            ([('chapter', ASCENDING), ('hasRates', ASCENDING)]),
            ([('parentHts', ASCENDING), ('indent', ASCENDING)]),
            ([('htsNumber', ASCENDING), ('dutyRates.general.parsedValue', ASCENDING)])
        ]
        
        for index in indexes:
            if isinstance(index, tuple):
                self.collection.create_index(index[0])
            else:
                self.collection.create_index(index)
        
        # Create text index for search
        self.collection.create_index([('searchText', TEXT)])
        
        logger.info("Indexes created successfully")
    
    def upload_documents(self, documents: List[Dict[str, Any]], batch_size: int = 1000):
        """Upload documents to MongoDB in batches"""
        logger.info(f"Uploading {len(documents)} documents to MongoDB...")
        
        # Clear existing collection
        self.collection.delete_many({})
        
        # Insert in batches
        for i in range(0, len(documents), batch_size):
            batch = documents[i:i + batch_size]
            try:
                result = self.collection.insert_many(batch, ordered=False)
                logger.info(f"Inserted batch {i//batch_size + 1}: {len(result.inserted_ids)} documents")
            except BulkWriteError as e:
                logger.error(f"Bulk write error: {e.details}")
                
        logger.info("Upload complete")
    
    def verify_upload(self):
        """Verify the upload and print statistics"""
        total_docs = self.collection.count_documents({})
        docs_with_rates = self.collection.count_documents({'hasRates': True})
        leaf_nodes = self.collection.count_documents({'isLeaf': True})
        
        logger.info(f"\nUpload Statistics:")
        logger.info(f"Total documents: {total_docs}")
        logger.info(f"Documents with duty rates: {docs_with_rates}")
        logger.info(f"Leaf nodes: {leaf_nodes}")
        
        # Sample queries
        logger.info("\nSample queries:")
        
        # Find a document with children
        parent_doc = self.collection.find_one({'isLeaf': False, 'htsNumber': {'$ne': None}})
        if parent_doc:
            logger.info(f"Parent document: {parent_doc['htsNumber']} - {parent_doc['description']}")
            logger.info(f"  Children: {parent_doc['children'][:5]}...")  # Show first 5
        
        # Find a document with duty rates
        rate_doc = self.collection.find_one({'hasRates': True})
        if rate_doc:
            logger.info(f"\nDocument with rates: {rate_doc['htsNumber']} - {rate_doc['description']}")
            if rate_doc['dutyRates']['general']:
                logger.info(f"  General rate: {rate_doc['dutyRates']['general']['rate']}")
    
    def close(self):
        """Close MongoDB connection"""
        self.client.close()


def main():
    """Main execution function"""
    # Configuration
    CSV_FILE_PATH = '../hts_gov_docs/Section01/htsdata.csv'  # Update this path
    MONGODB_URI = os.getenv("MONGO_URI")  # Update with your MongoDB connection string
    DATABASE_NAME = 'hts-csv-data'
    COLLECTION_NAME = 'hts-data'
    
    try:
        # Transform data
        # transformer = HTSDataTransformer()
        # documents = transformer.transform_csv_file(CSV_FILE_PATH)
        
        # # Upload to MongoDB
        # uploader = HTSMongoDBUploader(MONGODB_URI, DATABASE_NAME, COLLECTION_NAME)
        # uploader.create_indexes()
        # uploader.upload_documents(documents)
        # uploader.verify_upload()
        
        # logger.info("\nHTS data successfully uploaded to MongoDB!")
        
        # Example queries for your agent tool
        logger.info("\nExample queries for your agent tool:")
        print("""
# Find exact HTS code
result = db.hts.find_one({'htsNumber': '0101.21.00'})

# Find all children of a code
children = db.hts.find({'parentHts': '0101.21'})

# Search by description
results = db.hts.find({'$text': {'$search': 'breeding animals'}})

# Find items with specific duty rate
results = db.hts.find({
    'dutyRates.general.rateType': 'percentage',
    'dutyRates.general.parsedValue': {'$gt': 10}
})

# Get full hierarchy for an HTS code
hierarchy = db.hts.aggregate([
    {'$match': {'htsNumber': '0101.21.00.10'}},
    {'$graphLookup': {
        'from': 'hts',
        'startWith': '$parentHts',
        'connectFromField': 'parentHts',
        'connectToField': 'htsNumber',
        'as': 'fullHierarchy'
    }}
])
        """)

        client: MongoClient = MongoClient(MONGODB_URI, ssl=True, tlsCAFile=certifi.where())
        db = client[DATABASE_NAME]
        collection = db[COLLECTION_NAME]

        results = collection.find({'$text': {'$search': 'breeding animals'}})
        for r in results:
            print(r['htsNumber'])
        
    except Exception as e:
        logger.error(f"Error during execution: {str(e)}")
        raise
    finally:
        if 'uploader' in locals():
            uploader.close()


if __name__ == "__main__":
    main()