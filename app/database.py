from typing import Optional, Dict, Any, List
import mysql.connector
from mysql.connector import Error, pooling
import os
from dotenv import load_dotenv

load_dotenv()

class Database:
    _instance = None
    _pool = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Database, cls).__new__(cls)
            cls._instance._initialize_pool()
        return cls._instance

    def _initialize_pool(self):
        """Initialize connection pool"""
        try:
            db_config = {
                'host': os.getenv('DB_HOST', 'localhost'),
                'user': os.getenv('DB_USER', 'root'),
                'password': os.getenv('DB_PASSWORD', ''),
                'database': os.getenv('DB_NAME', 'auto_parts_db'),
                'port': int(os.getenv('DB_PORT', 3306)),
                'pool_name': 'auto_parts_pool',
                'pool_size': 5,
                'pool_reset_session': True
            }
            
            self._pool = mysql.connector.pooling.MySQLConnectionPool(**db_config)
            print("Database pool initialized successfully")
        except Error as e:
            print(f"Error initializing database pool: {e}")
            self._pool = None

    def get_connection(self):
        """Get connection from pool"""
        if self._pool:
            try:
                return self._pool.get_connection()
            except Error as e:
                print(f"Error getting connection: {e}")
                return None
        return None

    def execute_query(self, query: str, params: tuple = None) -> bool:
        """Execute INSERT, UPDATE, DELETE queries"""
        connection = self.get_connection()
        if not connection:
            return False
        
        try:
            cursor = connection.cursor()
            cursor.execute(query, params or ())
            connection.commit()
            cursor.close()
            return True
        except Error as e:
            print(f"Query execution error: {e}")
            if connection:
                connection.rollback()
            return False
        finally:
            if connection:
                connection.close()

    def fetch_one(self, query: str, params: tuple = None) -> Optional[Dict]:
        """Fetch single row"""
        connection = self.get_connection()
        if not connection:
            return None
        
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params or ())
            result = cursor.fetchone()
            cursor.close()
            return result
        except Error as e:
            print(f"Fetch one error: {e}")
            return None
        finally:
            if connection:
                connection.close()

    def fetch_all(self, query: str, params: tuple = None) -> List[Dict]:
        """Fetch all rows"""
        connection = self.get_connection()
        if not connection:
            return []
        
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params or ())
            results = cursor.fetchall()
            cursor.close()
            return results
        except Error as e:
            print(f"Fetch all error: {e}")
            return []
        finally:
            if connection:
                connection.close()

    def test_connection(self) -> bool:
        """Test database connection"""
        connection = self.get_connection()
        if connection:
            connection.close()
            return True
        return False

# Global database instance
db = Database()