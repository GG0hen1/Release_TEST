# main.py - 완전한 FastAPI 백엔드
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import requests
import os
from dotenv import load_dotenv
import asyncio
import json
from datetime import datetime
from collections import Counter
import re

load_dotenv()

app = FastAPI(
    title="YouTube Trend Analyzer API",
    description="YouTube 트렌드 분석 및 키워드 추출 API",
    version="1.0.0"
)

# CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

# 데이터 모델
class VideoInfo(BaseModel):
    video_id: str
    title: str
    channel_name: str
    view_count: int
    like_count: int
    comment_count: int
    published_at: str
    thumbnail_url: str
    category_id: str

class TrendAnalysis(BaseModel):
    keywords: List[dict]
    categories: dict
    total_views: int
    total_videos: int
    avg_engagement: float

# 헬스체크
@app.get("/")
async def root():
    return {
        "status": "running",
        "message": "YouTube Trend Analyzer API",
        "version": "1.0.0",
        "endpoints": [
            "/api/popular-videos",
            "/api/analyze-trends",
            "/api/search-videos",
            "/api/stats",
            "/ws/realtime"
        ]
    }

# 인기 동영상 가져오기 (오류 처리 강화)
@app.get("/api/popular-videos")
async def get_popular_videos(
    max_results: int = 25,
    region_code: str = "KR",
    category_id: Optional[str] = None
):
    """인기 급상승 동영상 목록 조회"""
    try:
        if not YOUTUBE_API_KEY:
            raise HTTPException(status_code=500, detail="YouTube API 키가 설정되지 않았습니다")
        
        url = "https://www.googleapis.com/youtube/v3/videos"
        params = {
            "part": "snippet,statistics,contentDetails",
            "chart": "mostPopular",
            "regionCode": region_code,
            "maxResults": min(max_results, 50),  # 최대 50개로 제한
            "key": YOUTUBE_API_KEY
        }
        
        if category_id:
            params["videoCategoryId"] = category_id
        
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # 데이터 가공
        videos = []
        for item in data.get("items", []):
            video = {
                "id": item["id"],
                "title": item["snippet"]["title"],
                "channel": item["snippet"]["channelTitle"],
                "thumbnail": item["snippet"]["thumbnails"]["high"]["url"],
                "views": int(item["statistics"].get("viewCount", 0)),
                "likes": int(item["statistics"].get("likeCount", 0)),
                "comments": int(item["statistics"].get("commentCount", 0)),
                "published": item["snippet"]["publishedAt"],
                "category": item["snippet"].get("categoryId", "Unknown")
            }
            videos.append(video)
        
        return {
            "success": True,
            "count": len(videos),
            "videos": videos,
            "timestamp": datetime.now().isoformat()
        }
    
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="YouTube API 응답 시간 초과")
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"YouTube API 호출 실패: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")

# 트렌드 분석 (키워드 추출)
@app.post("/api/analyze-trends")
async def analyze_trends(video_titles: List[str]):
    """동영상 제목에서 트렌드 키워드 추출 및 분석"""
    try:
        if not video_titles:
            raise HTTPException(status_code=400, detail="분석할 제목이 없습니다")
        
        # 한글/영어 키워드 추출
        all_words = []
        for title in video_titles:
            # 특수문자 제거 및 단어 분리
            words = re.findall(r'[가-힣]+|[a-zA-Z]+', title)
            all_words.extend([w for w in words if len(w) > 1])
        
        # 빈도 계산
        word_freq = Counter(all_words)
        top_keywords = [
            {"keyword": word, "frequency": freq}
            for word, freq in word_freq.most_common(15)
        ]
        
        return {
            "success": True,
            "keywords": top_keywords,
            "total_words": len(all_words),
            "unique_words": len(word_freq),
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"트렌드 분석 실패: {str(e)}")

# 키워드 검색
@app.get("/api/search-videos")
async def search_videos(
    query: str,
    max_results: int = 20,
    order: str = "relevance"
):
    """키워드로 YouTube 동영상 검색"""
    try:
        if not query:
            raise HTTPException(status_code=400, detail="검색어를 입력해주세요")
        
        url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": min(max_results, 50),
            "order": order,
            "key": YOUTUBE_API_KEY
        }
        
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        return {
            "success": True,
            "count": len(data.get("items", [])),
            "results": data.get("items", []),
            "query": query
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"검색 실패: {str(e)}")

# 통계 데이터
@app.get("/api/stats")
async def get_stats():
    """전체 통계 데이터 조회"""
    try:
        videos_data = await get_popular_videos(max_results=50)
        videos = videos_data["videos"]
        
        total_views = sum(v["views"] for v in videos)
        total_likes = sum(v["likes"] for v in videos)
        avg_views = total_views // len(videos) if videos else 0
        
        return {
            "total_videos": len(videos),
            "total_views": total_views,
            "total_likes": total_likes,
            "avg_views": avg_views,
            "engagement_rate": round((total_likes / total_views * 100) if total_views > 0 else 0, 2)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"통계 조회 실패: {str(e)}")

# WebSocket - 실시간 업데이트
@app.websocket("/ws/realtime")
async def websocket_realtime(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            # 30초마다 최신 데이터 전송
            videos_data = await get_popular_videos(max_results=10)
            await websocket.send_json({
                "type": "update",
                "data": videos_data,
                "timestamp": datetime.now().isoformat()
            })
            await asyncio.sleep(30)
    except WebSocketDisconnect:
        print("WebSocket 연결 종료")
    except Exception as e:
        print(f"WebSocket 오류: {e}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
