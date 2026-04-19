"""
Motor de processamento de trades — Weighted Average Price (WAP).
"""
import logging
import math
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Protocol

import pandas as pd

from .constants import EPSILON, EXCLUDED_QUOTE_ASSETS, ZERO
from .models import StandardizedTrade, TradeSide
from .utils import safe_divide

logger = logging.getLogger(__name__)


class MarketDataInterface(Protocol):
    """Interface para obter dados de mercado necessários para o processamento."""
    def convert_to_reporting(self, amount: Decimal, currency: str, date: datetime) -> tuple[Decimal, Decimal]:
        """Converte valor para (USDT, BRL)."""
        ...
        
    def get_rate_usdt_brl(self, date: datetime) -> float:
        """Retorna cotação USDT/BRL para uma data."""
        ...


class AssetPosition:
    """
    Estado de posição de um ativo com tracking de PM em BRL e USDT.
    """
    __slots__ = ['symbol', 'inventory', 'avg_price_usdt', 'total_cost_usdt',
                 'avg_price_brl', 'total_cost_brl']
    
    def __init__(self, symbol: str):
        self.symbol = symbol
        self.inventory = ZERO
        self.avg_price_usdt = ZERO
        self.total_cost_usdt = ZERO
        self.avg_price_brl = ZERO
        self.total_cost_brl = ZERO
    
    def _reset(self) -> None:
        self.inventory = ZERO
        self.avg_price_usdt = ZERO
        self.total_cost_usdt = ZERO
        self.avg_price_brl = ZERO
        self.total_cost_brl = ZERO
    
    def _check_zero(self) -> None:
        if abs(self.inventory) <= EPSILON:
            self._reset()
    
    def buy(self, qty: Decimal, price_usdt: Decimal, price_brl: Decimal,
            fee_usdt: Decimal = ZERO, fee_brl: Decimal = ZERO) -> None:
        new_inventory = self.inventory + qty
        if new_inventory == ZERO:
            self._reset()
            return
        
        new_cost_usdt = (self.inventory * self.avg_price_usdt) + (qty * price_usdt) + fee_usdt
        self.avg_price_usdt = safe_divide(new_cost_usdt, new_inventory)
        self.total_cost_usdt = new_cost_usdt
        
        new_cost_brl = (self.inventory * self.avg_price_brl) + (qty * price_brl) + fee_brl
        self.avg_price_brl = safe_divide(new_cost_brl, new_inventory)
        self.total_cost_brl = new_cost_brl
        
        self.inventory = new_inventory
    
    def sell(self, qty: Decimal, price_usdt: Decimal, price_brl: Decimal,
             fee_usdt: Decimal = ZERO, fee_brl: Decimal = ZERO) -> Dict[str, Decimal]:
        pnl_usdt = ((price_usdt - self.avg_price_usdt) * qty) - fee_usdt
        pnl_brl = ((price_brl - self.avg_price_brl) * qty) - fee_brl
        
        self.inventory -= qty
        self.total_cost_usdt = self.inventory * self.avg_price_usdt
        self.total_cost_brl = self.inventory * self.avg_price_brl
        
        self._check_zero()
        
        return {'USDT': pnl_usdt, 'BRL': pnl_brl}
    
    def transfer_out(self, qty: Decimal) -> None:
        if self.inventory > ZERO:
            ratio = min(safe_divide(qty, self.inventory), Decimal('1'))
            cost_reduction_usdt = self.total_cost_usdt * ratio
            cost_reduction_brl = self.total_cost_brl * ratio
        else:
            cost_reduction_usdt = ZERO
            cost_reduction_brl = ZERO
        
        self.inventory -= qty
        self.total_cost_usdt -= cost_reduction_usdt
        self.total_cost_brl -= cost_reduction_brl
        
        self._check_zero()
    
    def transfer_in(self, qty: Decimal, price_usdt: Decimal, price_brl: Decimal) -> None:
        self.buy(qty, price_usdt, price_brl)


class TradeProcessor:
    """Motor WAP para processar trades de forma sequencial."""
    
    def __init__(self, market_data: MarketDataInterface, initial_balances: Dict[str, Decimal] | None = None):
        self.market_data = market_data
        self.positions: Dict[str, AssetPosition] = {}
        self.initial_balances = initial_balances or {}
        
        for symbol, qty in self.initial_balances.items():
            pos = self.get_position(symbol)
            pos.inventory = Decimal(str(qty))
    
    def get_position(self, symbol: str) -> AssetPosition:
        if symbol not in self.positions:
            self.positions[symbol] = AssetPosition(symbol=symbol)
        return self.positions[symbol]
    
    def process_trades(self, trades: List[StandardizedTrade], step_usdt: float = 5000.0,
                        current_usdtbrl: float = 0.0) -> pd.DataFrame:
        snapshots = []
        for trade in trades:
            snapshots.append(self._process_single_trade(trade, step_usdt, current_usdtbrl))
        return pd.DataFrame(snapshots)
    
    def _process_single_trade(self, trade: StandardizedTrade, step_usdt: float, current_usdtbrl: float = 0.0) -> dict:
        is_deposit = bool(trade.trade_id and str(trade.trade_id).startswith('DEP_'))
        is_withdrawal = bool(trade.trade_id and str(trade.trade_id).startswith('SAQ_'))
        is_transfer = is_deposit or is_withdrawal
        
        event_tipo = 'Depósito' if is_deposit else 'Saque' if is_withdrawal else 'Trade'
        pos = self.get_position(trade.base_asset)
        
        val_usdt, val_brl = self.market_data.convert_to_reporting(
            trade.amount_quote, trade.quote_asset, trade.dt_utc
        )
        cotacao_usdt_brl = self.market_data.get_rate_usdt_brl(trade.dt_utc)
        
        unit_price_usdt = safe_divide(val_usdt, trade.qty)
        unit_price_brl = safe_divide(val_brl, trade.qty)
        
        fee_display = ''
        fee_usdt = ZERO
        fee_brl = ZERO
        fee_base_qty = ZERO
        
        if trade.fee_amount and trade.fee_amount > ZERO and trade.fee_currency:
            try:
                fee_usdt, fee_brl = self.market_data.convert_to_reporting(
                    trade.fee_amount, trade.fee_currency, trade.dt_utc
                )
            except Exception as e:
                logger.warning(f"Erro convertendo taxa: {e}")
            
            fee_pos = self.get_position(trade.fee_currency)
            fee_pos.inventory -= trade.fee_amount
            if fee_pos.inventory > ZERO:
                fee_pos.total_cost_usdt = fee_pos.inventory * fee_pos.avg_price_usdt
                fee_pos.total_cost_brl = fee_pos.inventory * fee_pos.avg_price_brl
            
            fee_display = f"{trade.fee_amount} {trade.fee_currency}"
            if trade.fee_currency == trade.base_asset:
                fee_base_qty = trade.fee_amount
        
        pnl = {'USDT': ZERO, 'BRL': ZERO}
        
        if is_withdrawal:
            pos.transfer_out(trade.qty)
        elif is_deposit:
            pos.transfer_in(trade.qty, unit_price_usdt, unit_price_brl)
        elif trade.side == TradeSide.BUY:
            pos.buy(trade.qty, unit_price_usdt, unit_price_brl, fee_usdt, fee_brl)
        else:
            pnl = pos.sell(trade.qty, unit_price_usdt, unit_price_brl, fee_usdt, fee_brl)
        
        quote_pos = self.get_position(trade.quote_asset)
        if not is_transfer and trade.quote_asset not in EXCLUDED_QUOTE_ASSETS:
            self._update_quote_position(trade, val_usdt, val_brl)
            
        estoque_par = quote_pos.inventory
        
        qty_signed = trade.qty if is_deposit else -trade.qty if is_withdrawal else (trade.qty if trade.side == TradeSide.BUY else -trade.qty)
        val_usdt_total = -(val_usdt + fee_usdt) if trade.side == TradeSide.BUY else (val_usdt - fee_usdt)
        val_brl_total = -(val_brl + fee_brl) if trade.side == TradeSide.BUY else (val_brl - fee_brl)
        
        faixa_min_usdt = faixa_max_usdt = faixa_min_brl = faixa_max_brl = None
        if trade.base_asset == "BTC" and step_usdt > 0:
            faixa_min_usdt = math.floor(float(unit_price_usdt) / step_usdt) * step_usdt
            faixa_max_usdt = faixa_min_usdt + step_usdt
            step_brl = step_usdt * current_usdtbrl
            if step_brl > 0:
                faixa_min_brl = math.floor(float(unit_price_brl) / step_brl) * step_brl
                faixa_max_brl = faixa_min_brl + step_brl

        operacao = 'C' if is_deposit else 'V' if is_withdrawal else ('C' if trade.side == TradeSide.BUY else 'V')
        
        return {
            'Date': trade.dt_utc,
            'Corretora': trade.exchange,
            'Pair': trade.symbol,
            'Side': trade.side.value,
            'Tipo': event_tipo,
            'Papel': trade.base_asset,
            'Moeda Par': trade.quote_asset,
            'Operacao': operacao,
            'Quantidade': qty_signed,
            'Preco': trade.price,
            'Papel YF': f"{trade.base_asset}-{trade.quote_asset}",
            'Estoque': pos.inventory,
            'Estoque Par': estoque_par,
            'Preço (BRL)': unit_price_brl,
            'Taxa (BRL)': -fee_brl,
            'Valor Total (BRL)': val_brl_total,
            'PM (BRL)': pos.avg_price_brl,
            'Custo Total (BRL)': pos.total_cost_brl,
            'Realizado (BRL)': pnl['BRL'] if trade.side == TradeSide.SELL else ZERO,
            'Faixa Min (BRL)': faixa_min_brl,
            'Faixa Max (BRL)': faixa_max_brl,
            'Preço (USDT)': unit_price_usdt,
            'Taxa (USDT)': -fee_usdt,
            'Valor Total (USDT)': val_usdt_total,
            'PM (USDT)': pos.avg_price_usdt,
            'Custo Total (USDT)': pos.total_cost_usdt,
            'Realizado (USDT)': pnl['USDT'] if trade.side == TradeSide.SELL else ZERO,
            'Faixa Min (USDT)': faixa_min_usdt,
            'Faixa Max (USDT)': faixa_max_usdt,
            'Taxa': fee_display,
            'Taxa Base Qty': float(fee_base_qty),
            'Cotacao Dolar': cotacao_usdt_brl,
        }
    
    def _update_quote_position(self, trade: StandardizedTrade, val_usdt: Decimal, val_brl: Decimal) -> None:
        quote_pos = self.get_position(trade.quote_asset)
        implied_price_usdt = safe_divide(val_usdt, trade.amount_quote)
        implied_price_brl = safe_divide(val_brl, trade.amount_quote)
        
        if trade.side == TradeSide.BUY:
            quote_pos.sell(trade.amount_quote, implied_price_usdt, implied_price_brl)
        else:
            quote_pos.buy(trade.amount_quote, implied_price_usdt, implied_price_brl)
