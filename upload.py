import mysql.connector
import time
from datetime import datetime
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from dotenv import load_dotenv

load_dotenv()

class Document:
    def __init__(self, page_content, metadata=None, id=None):
        self.page_content = page_content
        self.metadata = metadata if metadata is not None else {}
        self.id = id

# Step 1: MySQL에 연결
db = mysql.connector.connect(
    host="localhost",        
    user="root",            
    password="12345678",    
    database="crawled"      
)

cursor = db.cursor()

# Step 2: 테이블에서 데이터를 배열로 변환
def crawled_data_to_array():
    fetch_query = "SELECT id, title, link, content, date FROM swpre"
    cursor.execute(fetch_query)
    rows = cursor.fetchall()
    return rows

def store_array_to_vector_db():
    # 요청당 토큰 초과 방지를 위해 batch_size를 작게
    # (문서가 길 수 있으니 안전하게 50으로 설정)
    BATCH_SIZE = 50

    # 임베딩 클라이언트도 내부 배치 크기를 줄여 안전망 하나 더
    embedding = OpenAIEmbeddings(model='text-embedding-3-large')
    index_name = 'hansung-notices'

    rows = crawled_data_to_array()
    documents = []
    for id, title, link, content, pub_date in rows:
        # 날짜를 UNIX 타임스탬프로 변환 (원래 로직 유지)
        date_object = datetime.strptime(str(pub_date), "%Y-%m-%d %H:%M:%S")
        unix_timestamp = int(time.mktime(date_object.replace(hour=0, minute=0, second=0, microsecond=0).timetuple()))
        
        # 문서 내용 생성 (원래 로직 유지)
        combined_content = f"Title: {title}\nLink: {link}\nContent: {content}"
        metadata = {
            'title': title,
            'link': link,
            'expiry_date': unix_timestamp
        }
        documents.append(Document(combined_content, metadata, id=str(id)))

    # ---- 여기부터만 기존과 다름: 배치 업로드 ----
    database = None
    total = len(documents)
    for i in range(0, total, BATCH_SIZE):
        batch = documents[i:i + BATCH_SIZE]
        if i == 0:
            # 첫 배치는 from_documents로 인덱스 초기화/생성
            database = PineconeVectorStore.from_documents(batch, embedding, index_name=index_name)
        else:
            # 이후 배치는 add_documents로 추가
            database.add_documents(batch)
        print(f"[INFO] {i + len(batch)}/{total} 업로드 완료")
    # -------------------------------------------

    print(f"{len(documents)}개의 문서가 Pinecone에 업로드되었습니다.")

store_array_to_vector_db()

cursor.close()
db.close()
