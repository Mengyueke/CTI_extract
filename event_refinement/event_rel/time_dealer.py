from dateparser.date import DateDataParser
from datetime import datetime
from dateparser.search import search_dates

def normalize_time(report_date: str, event_date: str) -> str:
    """
    将事件时间字符串归一化为 yyyy-mm-dd 格式。
    若为相对时间（如 'yesterday'），基于报告时间进行解析。
    """
    try:
        base_time = datetime.strptime(report_date, "%Y-%m-%d")

        settings = {
            'RELATIVE_BASE': base_time,
                'DATE_ORDER': 'YMD'
        }
        # 获取有效时间描述
        parsed_time = search_dates(
            event_date,
            settings=settings
        )
        if not parsed_time:
            return None
        
        # 解析有效时间描述
        ddp = DateDataParser(settings=settings)
        parsed_date = ddp.get_date_data(parsed_time[0][0]) 
        
        # 根据精度解析出字符串返回
        date_obj = parsed_date["date_obj"]
        period = parsed_date["period"]
        
        return f"{date_obj.year}-{date_obj.month:02d}-{date_obj.day:02d}"
        if period == 'year':
            return f"{date_obj.year}-0-0"
        elif period == 'month':
            return f"{date_obj.year}-{date_obj.month:02d}-0"
        else:
            return f"{date_obj.year}-{date_obj.month:02d}-{date_obj.day:02d}"


    except Exception as e:
        print(f"[Error] Failed to parse '{event_date}': {e}")
        return None
    
if __name__ == "__main__":
    
    a = normalize_time('2025-11-8', "2 months ago")
    print(a)

