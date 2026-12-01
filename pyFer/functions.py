import pandas as pd 
import polars as pl
########################################################################################################
filterwarnings('ignore')
# local imports
from .metrics import *
########################################################################################################
# calculate AOD in 550nm using aeronet data ############################################################
########################################################################################################
########################################################################################################
# create datetime column if your data don't have datetime column #######################################



class StylePlots:
    def __init__(self,
                 data,
                 x_col,
                 y_col,
                 std_val_x,
                 std_val_y,
                 x_label,
                 y_label,
                 title,
                 axis,
                 despine=True):
        if isinstance(data, pl.DataFrame):
            self.data = data.to_pandas()
        else:
            self.data = data
            
        self.x_col = x_col
        self.y_col = y_col
        self.std_val_x = std_val_x
        self.std_val_y = std_val_y
        self.title = title 
        self.x_label = x_label 
        self.y_label = y_label
        self.axis = axis
        self.despine = despine

    def plot_matchup(self, color_array=None, calc_density=True, global_density_max=None, cmap='hot', size=4):
        """
        Função mestra para plotagem. Substitui as 3 funções antigas.
        - Para emular 'Plots_aero_vs_MCD_single_plot': Não passe argumentos.
        - Para emular 'Plots_aero_vs_MCD': Passe 'global_density_max'.
        - Para emular 'PlotAeroxMCD': Passe o array em 'color_array' e 'calc_density=False'.
        """
        # Configuração das barras de erro
        errorbar_kwargs = {
            'xerr': self.data[self.std_val_x] if self.std_val_x in self.data else None,
            'yerr': self.data[self.std_val_y] if self.std_val_y in self.data else None,
            'fmt': 'o',
            'color': 'none',
            'markersize': 3,
            'ecolor': 'gray',
            'alpha': 0.3,
            'capsize': 2 
        }
        if errorbar_kwargs['xerr'] is None: del errorbar_kwargs['xerr']
        if errorbar_kwargs['yerr'] is None: del errorbar_kwargs['yerr']
        
        self.axis.errorbar(self.data[self.x_col], self.data[self.y_col], **errorbar_kwargs)
        
        if self.despine:
             sns.despine(left=False, bottom=False)
             
        # Métricas úteis
        ee = expected_error_AOD(self.data[self.x_col], self.data[self.y_col])
        rmse = rmse_dataframe(self.data, self.x_col, self.y_col)
        n_samples = len(self.data)
        
        # Máscara para ignorar NaNs na regressão e densidade
        mask = ~np.isnan(self.data[self.x_col]) & ~np.isnan(self.data[self.y_col])
        x, y = self.data[self.x_col][mask], self.data[self.y_col][mask]
        
        # Lógica de Cor (Densidade KDE vs Array Externo)
        vmin, vmax = None, None
        if color_array is not None:
            # Usa variável externa (Ex: Angstrom Exponent)
            c_data = color_array
        elif calc_density:
            # Calcula densidade KDE
            xy = np.vstack([x, y])
            density = gaussian_kde(xy)(xy)
            density_min = 0
            
            d_max = global_density_max if global_density_max is not None else density.max()
            c_data = (density - density_min) / (d_max - density_min)
            vmin, vmax = 0, 1
        else:
            c_data = 'blue' # Fallback
            
        # Plot Principal: Regressão Linear, Scatter e Linha 1:1
        sns.regplot(data=self.data, x=self.x_col, y=self.y_col, ci=95, color='darkred',
                    scatter=False, ax=self.axis, line_kws={'linewidth': 0.7}, label='Linear Fit')
                    
                    
        sc = self.axis.scatter(x, y, c=c_data, cmap=cmap, s=size, edgecolors='none', zorder=2, vmin=vmin, vmax=vmax)
        
        min_val = min(self.data[self.x_col].min(), self.data[self.y_col].min())
        max_val = max(self.data[self.x_col].max(), self.data[self.y_col].max())
        line1to1 = self.axis.plot([min_val, max_val], [min_val, max_val], c='lightsteelblue', linestyle='--', label='1x1 line', lw=0.7)
        
        # Estatísticas da Regressão
        slope, intercept, r_value, p_value, std_err = linregress(x, y)
        alpha = 0.05
        df_deg = len(x) - 2
        t_crit = t.ppf(1 - alpha/2, df_deg)
        slope_ci = t_crit * std_err
        
        equation = f'Y = ({slope:.3f} ± {slope_ci:.3f})X {"+" if intercept >= 0 else ""} {intercept:.3f}'
            
        # Textbox com resultados
        self.axis.text(0.05, 0.95,
            f'R: {r_value:.3f} $p_{{val}}$: {p_value:.2e}\n'
            f'n: {n_samples}\n'
            f'EE: {ee:.2f}%\n'
            f'R$^{2}$: {r_value**2:.2f}\n'
            f'RMSE: {rmse:.2f}\n'
            f'std_err: {std_err:.2e}\n'
            f'{equation}',
            transform=self.axis.transAxes, fontsize=10, fontdict={'fontfamily':'serif'},
            verticalalignment='top')
        
        # Ajuste de Legendas
        error_caps = Line2D([0], [0], color='gray', linestyle='none', marker='_', 
                            markersize=10, markeredgewidth=1.5, alpha=0.5, label='STD_Value')
        
        handles, labels = self.axis.get_legend_handles_labels()
        # line1to1 retorna uma lista, pegamos o índice [0] para evitar bugs na legenda
        handles.extend([line1to1[0], error_caps]) 
        labels.extend(['1:1 Line', 'STD_Value'])
        self.axis.legend(handles=handles, labels=labels)

        # Títulos e Eixos
        self.axis.set_title(self.title, fontname='serif', fontsize=12)
        self.axis.set_xlabel(self.x_label, fontname='serif', fontsize=12)
        self.axis.set_ylabel(self.y_label, fontname='serif', fontsize=12)
        
        return sc


