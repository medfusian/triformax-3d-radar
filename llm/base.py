#!/usr/bin/env python3
"""
Базовые модели данных для LLM анализа
"""

from pydantic import BaseModel, Field


class LLMAnalysis(BaseModel):
    """
    Результат анализа 3D-модели коммерческим аналитиком.
    Возвращается в формате JSON из LLM.
    """

    approved: bool = Field(
        description="Одобрена ли модель для отправки (только score >= 8)"
    )
    score: int = Field(
        ge=1,
        le=10,
        description="Оценка модели от 1 до 10"
    )
    niche: str = Field(
        description="Ниша: Авто / Инструмент / Декор / Быт / Гейминг"
    )
    estimated_price_byn: str = Field(
        description="Вилка цены продажи в BYN (например '40-60 BYN')"
    )
    summary_ru: str = Field(
        description="Что это за товар и какую задачу решает (2 предложения)"
    )
    why_it_sells_ru: str = Field(
        description="Почему это купят и за счет чего хорошая маржа (1-2 предложения)"
    )
    print_notes_ru: str = Field(
        description="Рекомендуемый пластик (PLA/PETG), комплектующие, нюансы печати"
    )